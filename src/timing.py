from __future__ import annotations

import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

from .config import sha256_file
from .paths import TemplateError, load_json, write_json
from .script_utils import (
    consonant_key,
    devoicing_key,
    extract_narration_lines,
    grouped_token_similarity,
    keys_similarity,
    make_caption_phrases,
    normalize_token,
    phonetic_key,
    spoken_weight,
    tokenize_exact,
    verify_caption_wording,
)


SCRIPT_PROMPT_VERSION = 1
ASR_MATCHER_VERSION = 4
ASR_MATCH_THRESHOLD = 0.66
ASR_GROUP_THRESHOLD = 0.72
ASR_LOW_CONFIDENCE_THRESHOLD = 0.78
ASR_PROMPT_ACCEPT_RATIO = 0.85
ASR_MAX_PROMPT_GAP_S = 10.0


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def probe_media(path: Path) -> dict[str, Any]:
    proc = _run(
        [
            "ffprobe", "-v", "error", "-show_entries",
            "format=duration,size,bit_rate:stream=codec_name,sample_rate,channels,width,height,r_frame_rate,nb_frames",
            "-of", "json", str(path),
        ]
    )
    if proc.returncode != 0:
        raise TemplateError(f"ffprobe failed for {path}: {proc.stderr.strip()}")
    data = json.loads(proc.stdout)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    return {
        "path": str(path),
        "duration_s": duration,
        "size_bytes": int(data.get("format", {}).get("size", 0) or 0),
        "bit_rate": int(data.get("format", {}).get("bit_rate", 0) or 0),
        "streams": data.get("streams", []),
    }


def detect_speech_intervals(
    vo_path: Path,
    duration_s: float,
    noise_db: float = -32.0,
    min_silence_s: float = 0.22,
    min_phrase_s: float = 0.18,
) -> dict[str, Any]:
    proc = _run(
        [
            "ffmpeg", "-hide_banner", "-nostats", "-i", str(vo_path),
            "-af", f"silencedetect=noise={noise_db}dB:d={min_silence_s}",
            "-f", "null", "-",
        ]
    )
    if proc.returncode != 0:
        raise TemplateError(f"ffmpeg silencedetect failed: {proc.stderr.strip()[-500:]}")
    silences: list[dict[str, float]] = []
    open_start: float | None = None
    for line in proc.stderr.splitlines():
        match_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        match_end = re.search(r"silence_end:\s*([0-9.]+)", line)
        if match_start:
            open_start = float(match_start.group(1))
        if match_end and open_start is not None:
            silences.append({"start": open_start, "end": float(match_end.group(1))})
            open_start = None
    if open_start is not None:
        silences.append({"start": open_start, "end": duration_s})

    speech: list[dict[str, float]] = []
    cursor = 0.0
    for silence in silences:
        if silence["start"] - cursor >= min_phrase_s:
            speech.append({"start": round(cursor, 4), "end": round(silence["start"], 4)})
        cursor = max(cursor, silence["end"])
    if duration_s - cursor >= min_phrase_s:
        speech.append({"start": round(cursor, 4), "end": round(duration_s, 4)})
    if not speech and duration_s > 0:
        speech = [{"start": 0.0, "end": round(duration_s, 4)}]
    return {"silences": silences, "speech_intervals": speech}


def _voiced_to_time(offset: float, intervals: list[dict[str, float]]) -> float:
    remaining = max(0.0, offset)
    for index, span in enumerate(intervals):
        length = max(0.0, span["end"] - span["start"])
        if remaining <= length or index == len(intervals) - 1:
            return span["start"] + min(remaining, length)
        remaining -= length
    return intervals[-1]["end"]


def _align_tokens_to_intervals(
    tokens: list[str], intervals: list[dict[str, float]]
) -> list[dict[str, Any]]:
    weights = [spoken_weight(tok) for tok in tokens]
    total_weight = sum(weights) or 1.0
    total_voiced = sum(max(0.0, span["end"] - span["start"]) for span in intervals) or 1.0
    aligned: list[dict[str, Any]] = []
    consumed = 0.0
    for token, weight in zip(tokens, weights):
        start_offset = (consumed / total_weight) * total_voiced
        consumed += weight
        end_offset = (consumed / total_weight) * total_voiced
        start = _voiced_to_time(start_offset, intervals)
        end = _voiced_to_time(end_offset, intervals)
        if end <= start:
            end = min(intervals[-1]["end"], start + 0.06)
        aligned.append({"text": token, "start": round(start, 4), "end": round(end, 4), "source": "weighted_fallback"})
    return aligned


def _align_tokens_to_asr(
    script_tokens: list[str],
    asr_words: list[dict[str, Any]],
    duration_s: float,
) -> tuple[list[dict[str, Any]], float]:
    asr_clean: list[dict[str, Any]] = []
    for item in asr_words:
        raw = str(item.get("word", item.get("text", ""))).strip()
        if not normalize_token(raw):
            continue
        start = float(item.get("start", 0.0))
        end = float(item.get("end", 0.0))
        if end < start:
            end = start
        asr_clean.append({"norm": normalize_token(raw), "raw": raw, "start": start, "end": end})
    if not asr_clean or not script_tokens:
        return [], 0.0

    n, m = len(script_tokens), len(asr_clean)
    script_keys = [
        (normalize_token(token), phonetic_key(token)) for token in script_tokens
    ]
    asr_keys = [
        (item["norm"], phonetic_key(item["raw"])) for item in asr_clean
    ]
    script_dev = [devoicing_key(key) for _, key in script_keys]
    script_cons = [consonant_key(key) for _, key in script_keys]
    asr_dev = [devoicing_key(key) for _, key in asr_keys]
    asr_cons = [consonant_key(key) for _, key in asr_keys]
    pair_cache: dict[tuple[str, str], float] = {}
    sims: list[list[float]] = []
    for i in range(n):
        sn, sk = script_keys[i]
        sdev, scons = script_dev[i], script_cons[i]
        row: list[float] = []
        for j in range(m):
            an, ak = asr_keys[j]
            if sn == an and sn:
                row.append(1.0)
                continue
            cache_key = (sk, ak) if sk <= ak else (ak, sk)
            cached = pair_cache.get(cache_key)
            if cached is None:
                cached = keys_similarity(
                    sn, sk, sdev, scons,
                    an, ak, asr_dev[j], asr_cons[j],
                )
                pair_cache[cache_key] = cached
            elif sn == an and sn:
                cached = 1.0
            row.append(cached)
        sims.append(row)
    gap = -0.5
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0] = dp[i - 1][0] + gap
        back[i][0] = 1
    for j in range(1, m + 1):
        dp[0][j] = dp[0][j - 1] + gap
        back[0][j] = 2
    for i in range(1, n + 1):
        row, prev, choices, sim_row = dp[i], dp[i - 1], back[i], sims[i - 1]
        for j in range(1, m + 1):
            best = prev[j] + gap
            choice = 1
            value = row[j - 1] + gap
            if value > best:
                best, choice = value, 2
            sim = sim_row[j - 1]
            if sim >= ASR_MATCH_THRESHOLD:
                value = prev[j - 1] + sim - 0.5
                if value > best:
                    best, choice = value, 3
            row[j], choices[j] = best, choice

    matched: list[tuple[int, int, float]] = []
    i, j = n, m
    while i > 0 or j > 0:
        if i == 0:
            j -= 1
            continue
        if j == 0:
            i -= 1
            continue
        choice = back[i][j]
        if choice == 3:
            matched.append((i - 1, j - 1, sims[i - 1][j - 1]))
            i -= 1
            j -= 1
        elif choice == 1:
            i -= 1
        else:
            j -= 1
    matched.reverse()

    assigned: list[dict[str, Any] | None] = [None] * len(script_tokens)
    used_asr: set[int] = set()
    for script_idx, asr_idx, sim in matched:
        asr = asr_clean[asr_idx]
        used_asr.add(asr_idx)
        assigned[script_idx] = {
            "text": script_tokens[script_idx],
            "start": asr["start"],
            "end": asr["end"],
            "source": "stable_ts",
            "heard": True,
            "similarity": round(float(sim), 4),
            "asr_word": asr["raw"],
            "_asr_index": asr_idx,
        }

    def _split_span(start: float, end: float, indices: list[int]) -> list[tuple[float, float]]:
        weights = [spoken_weight(script_tokens[idx]) for idx in indices]
        total = sum(weights) or 1.0
        span = max(0.0, end - start)
        pieces: list[tuple[float, float]] = []
        cursor = start
        for offset, weight in enumerate(weights):
            piece_end = end if offset == len(weights) - 1 else cursor + span * (weight / total)
            piece_end = max(cursor, piece_end)
            pieces.append((cursor, min(end, piece_end)))
            cursor = pieces[-1][1]
        return pieces

    def _assign_group(indices: list[int], asr_idx: int, score: float) -> None:
        asr = asr_clean[asr_idx]
        pieces = _split_span(asr["start"], asr["end"], indices)
        for script_idx, (start, end) in zip(indices, pieces):
            assigned[script_idx] = {
                "text": script_tokens[script_idx],
                "start": start,
                "end": end,
                "source": "stable_ts_grouped",
                "heard": True,
                "similarity": round(float(score), 4),
                "asr_word": asr["raw"],
                "_asr_index": asr_idx,
            }

    # Merge consecutive unmatched script words captured by one ASR token (e.g. "us raat" -> "usraad").
    merge_candidates: list[tuple[float, int, int, int]] = []
    for asr_idx in range(m):
        if asr_idx in used_asr:
            continue
        for length in (3, 2):
            for start_idx in range(0, n - length + 1):
                group = list(range(start_idx, start_idx + length))
                if any(assigned[idx] is not None for idx in group):
                    continue
                prev_asr = max(
                    (assigned[k]["_asr_index"] for k in range(start_idx) if assigned[k] is not None),
                    default=-1,
                )
                next_asr = min(
                    (assigned[k]["_asr_index"] for k in range(start_idx + length, n) if assigned[k] is not None),
                    default=m,
                )
                if not (prev_asr < asr_idx < next_asr):
                    continue
                score = grouped_token_similarity(
                    [script_tokens[idx] for idx in group], asr_clean[asr_idx]["raw"]
                )
                if score >= ASR_GROUP_THRESHOLD:
                    merge_candidates.append((score, start_idx, length, asr_idx))
    for score, start_idx, length, asr_idx in sorted(
        merge_candidates, key=lambda item: (-item[0], -item[2], item[1])
    ):
        group = list(range(start_idx, start_idx + length))
        if asr_idx in used_asr or any(assigned[idx] is not None for idx in group):
            continue
        _assign_group(group, asr_idx, score)
        used_asr.add(asr_idx)

    # Absorb an unmatched neighbour into an already matched ASR token when the joint match is stronger.
    for script_idx in range(n):
        if assigned[script_idx] is not None:
            continue
        for neighbour in (script_idx - 1, script_idx + 1):
            if not (0 <= neighbour < n) or assigned[neighbour] is None:
                continue
            asr_idx = int(assigned[neighbour]["_asr_index"])
            lo = neighbour
            while lo - 1 >= 0 and assigned[lo - 1] is not None and assigned[lo - 1]["_asr_index"] == asr_idx:
                lo -= 1
            hi = neighbour
            while hi + 1 < n and assigned[hi + 1] is not None and assigned[hi + 1]["_asr_index"] == asr_idx:
                hi += 1
            if script_idx == lo - 1:
                group = [script_idx, *range(lo, hi + 1)]
            elif script_idx == hi + 1:
                group = [*range(lo, hi + 1), script_idx]
            else:
                continue
            current = float(assigned[neighbour].get("similarity", 0.0))
            score = grouped_token_similarity(
                [script_tokens[idx] for idx in group], asr_clean[asr_idx]["raw"]
            )
            if score >= max(ASR_LOW_CONFIDENCE_THRESHOLD, current + 0.01):
                _assign_group(group, asr_idx, score)
                break

    # Fill deletions/gaps in contiguous runs by interpolation between known neighbours.
    known_indices = [i for i, item in enumerate(assigned) if item is not None]
    idx = 0
    while idx < len(assigned):
        if assigned[idx] is not None:
            idx += 1
            continue
        run_start = idx
        while idx < len(assigned) and assigned[idx] is None:
            idx += 1
        run_end = idx
        prev_idx = max((k for k in known_indices if k < run_start), default=None)
        next_idx = min((k for k in known_indices if k >= run_end), default=None)
        if prev_idx is None and next_idx is None:
            start, end = 0.0, duration_s
        elif prev_idx is None:
            start, end = 0.0, assigned[next_idx]["start"]
        elif next_idx is None:
            start, end = assigned[prev_idx]["end"], duration_s
        else:
            start, end = assigned[prev_idx]["end"], assigned[next_idx]["start"]
        run_weights = [spoken_weight(tok) for tok in script_tokens[run_start:run_end]]
        total_weight = sum(run_weights) or 1.0
        span = max(0.0, end - start)
        cursor = start
        for offset, weight in enumerate(run_weights):
            slot = span * (weight / total_weight)
            assigned[run_start + offset] = {
                "text": script_tokens[run_start + offset],
                "start": cursor,
                "end": min(end, cursor + slot),
                "source": "gap_interpolated",
                "heard": False,
            }
            cursor += slot

    # Enforce monotonic timings and sane bounds.
    result: list[dict[str, Any]] = []
    previous_end = 0.0
    for item in assigned:
        assert item is not None
        start = max(previous_end, float(item["start"]), 0.0)
        end = max(start + 0.02, float(item["end"]))
        end = min(max(duration_s, start + 0.02), end)
        start = min(start, max(0.0, end - 0.02))
        record: dict[str, Any] = {
            "text": item["text"],
            "start": round(start, 4),
            "end": round(end, 4),
            "source": item["source"],
            "heard": bool(item.get("heard", False)) and item["source"] in {"stable_ts", "stable_ts_grouped"},
        }
        if item.get("similarity") is not None:
            record["similarity"] = round(float(item["similarity"]), 4)
        if item.get("asr_word"):
            record["asr_word"] = item["asr_word"]
        result.append(record)
        previous_end = end
    heard_count = sum(1 for item in result if item["heard"])
    ratio = heard_count / len(result) if result else 0.0
    return result, ratio


def _build_phrase_records(
    lines: list[str],
    word_times: list[dict[str, Any]],
    style: dict[str, Any],
    caption_rules: dict[str, Any] | None = None,
    legacy_color_phrases: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    rules = dict(style.get("captions", {}))
    if caption_rules:
        rules.update(caption_rules)
    rules.setdefault("max_words_per_chunk", int(style.get("captions", {}).get("max_words_per_chunk", 4)))
    line_tokens = [tokenize_exact(line) for line in lines]
    flat_tokens = [tok for tokens in line_tokens for tok in tokens]
    if len(flat_tokens) != len(word_times):
        raise TemplateError(
            f"Internal timing mismatch: {len(flat_tokens)} script tokens vs {len(word_times)} timings."
        )
    phrase_defaults = make_caption_phrases(line_tokens, rules=rules)
    phrases: list[dict[str, Any]] = []
    cursor = 0
    for phrase_index, (tokens, phrase_default) in enumerate(zip(line_tokens, phrase_defaults)):
        phrase_times = word_times[cursor:cursor + len(tokens)]
        cursor += len(tokens)
        start = phrase_times[0]["start"]
        end = phrase_times[-1]["end"]
        phrases.append(
            {
                "start": round(start, 4),
                "end": round(end, 4),
                "tokens": tokens,
                "chunks": phrase_default["chunks"],
                "word_times": [
                    {
                        "text": item["text"],
                        "start": item["start"],
                        "end": item["end"],
                        "source": item["source"],
                        "heard": item.get("heard", True),
                        **({"similarity": item["similarity"]} if "similarity" in item else {}),
                        **({"asr_word": item["asr_word"]} if "asr_word" in item else {}),
                    }
                    for item in phrase_times
                ],
            }
        )
    return phrases


def _enforce_caption_gaps(phrases: list[dict[str, Any]], gap_s: float, min_phrase_s: float) -> None:
    for index, phrase in enumerate(phrases):
        if index + 1 < len(phrases):
            next_start = phrases[index + 1]["start"]
            candidate_end = min(phrase["end"], max(phrase["start"] + min_phrase_s, next_start - gap_s))
            phrase["end"] = round(candidate_end, 4)


def _venv_python() -> Path | None:
    root = Path(__file__).resolve().parents[1]
    for candidate in (root / ".venv" / "Scripts" / "python.exe", root / ".venv" / "bin" / "python"):
        if candidate.exists():
            return candidate
    return None


def stable_ts_available() -> bool:
    return importlib.util.find_spec("stable_whisper") is not None or _venv_python() is not None


def _stable_ts_via_venv(
    vo_path: Path,
    *,
    models: list[str],
    devices: list[str],
    model_dir: Path,
    cache_dir: Path,
    script_path: Path | None,
    language: str,
    mode: str,
) -> dict[str, Any] | None:
    python = _venv_python()
    if python is None:
        return None
    worker = Path(__file__).resolve().parent / "asr_worker.py"
    out_path = cache_dir / f"stable_ts_{mode}.raw.json"
    tmp_path = cache_dir / f"stable_ts_{mode}.raw.tmp.json"
    cache_dir.mkdir(parents=True, exist_ok=True)
    try:
        tmp_path.unlink()
    except FileNotFoundError:
        pass
    env = os.environ.copy()
    for key in ("PIP_NO_INDEX", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"):
        env.pop(key, None)
    command = [
        str(python), str(worker),
        "--audio", str(vo_path),
        "--out", str(tmp_path),
        "--models", ",".join(models),
        "--devices", ",".join(devices),
        "--model-dir", str(model_dir),
    ]
    if script_path is not None and script_path.exists():
        command.extend(["--script", str(script_path)])
    if language:
        command.extend(["--language", language])
    proc = subprocess.run(
        command,
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
    )
    if not tmp_path.exists():
        return {"ok": False, "error": (proc.stderr or proc.stdout or "stable-ts worker failed").strip()[-600:]}
    try:
        payload = json.loads(tmp_path.read_text(encoding="utf-8"))
    except Exception as exc:
        try:
            tmp_path.unlink()
        except OSError:
            pass
        return {"ok": False, "error": f"stable-ts worker output unreadable: {exc}"}
    payload["returncode"] = proc.returncode
    if payload.get("ok"):
        tmp_path.replace(out_path)
    else:
        try:
            tmp_path.unlink()
        except OSError:
            pass
    return payload


def transcribe_stable_ts(vo_path: Path, model_name: str = "base") -> list[dict[str, Any]]:
    if not stable_ts_available():
        raise TemplateError("stable-ts is not installed; install it only after user approval.")
    import stable_whisper  # type: ignore

    model = stable_whisper.load_model(model_name)
    result = model.transcribe(str(vo_path), word_timestamps=True, verbose=False)
    raw_words: list[Any] = []
    if hasattr(result, "all_words"):
        raw_words = list(result.all_words())
    else:
        for segment in getattr(result, "segments", []):
            raw_words.extend(getattr(segment, "words", []) or [])
    words: list[dict[str, Any]] = []
    for item in raw_words:
        word = getattr(item, "word", None) or getattr(item, "text", None) or (item.get("word") if isinstance(item, dict) else None)
        start = getattr(item, "start", None) if not isinstance(item, dict) else item.get("start")
        end = getattr(item, "end", None) if not isinstance(item, dict) else item.get("end")
        if word is None or start is None or end is None:
            continue
        words.append({"word": str(word), "start": float(start), "end": float(end)})
    if not words:
        raise TemplateError("stable-ts returned no word timestamps.")
    return words


def _read_stable_ts_cached(cache_dir: Path, vo_path: Path, vo_sha: str, script_sha: str,
                           script_path: Path | None, model_name: str,
                           fallback_models: list[str], devices: list[str],
                           model_dir: Path, language: str, use_prompt: bool,
                           force: bool) -> dict[str, Any] | None:
    mode = "prompt" if (use_prompt and script_path is not None and script_path.exists()) else "noprompt"
    raw_path = cache_dir / f"stable_ts_{mode}.raw.json"
    meta_path = cache_dir / f"stable_ts_{mode}.meta.json"
    key = {
        "vo_sha256": vo_sha,
        "script_sha256": script_sha if mode == "prompt" else None,
        "models": [model_name, *fallback_models],
        "devices": devices,
        "prompt_version": SCRIPT_PROMPT_VERSION if mode == "prompt" else None,
        "language": language or "auto",
        "mode": mode,
    }
    if raw_path.exists() and meta_path.exists() and not force:
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            raw = json.loads(raw_path.read_text(encoding="utf-8"))
            if meta.get("cache_key") == key and raw.get("ok"):
                raw["cache_hit"] = True
                raw["prompt_mode"] = mode
                return raw
        except Exception:
            pass
    payload = _stable_ts_via_venv(
        vo_path,
        models=[model_name, *fallback_models],
        devices=devices,
        model_dir=model_dir,
        cache_dir=cache_dir,
        script_path=script_path if mode == "prompt" else None,
        language=language,
        mode=mode,
    )
    if payload is None:
        return None
    payload["cache_hit"] = False
    payload["prompt_mode"] = mode
    meta_path.write_text(json.dumps({"cache_key": key, "payload": {k: v for k, v in payload.items() if k != "words"}}, indent=2) + "\n", encoding="utf-8")
    return payload


def _max_word_gap_s(asr_words: list[dict[str, Any]], duration_s: float) -> float:
    spans: list[tuple[float, float]] = []
    for word in asr_words:
        if word.get("start") is None or word.get("end") is None:
            continue
        start = max(0.0, float(word["start"]))
        end = min(duration_s, max(start, float(word["end"])))
        spans.append((start, end))
    spans.sort(key=lambda item: item[0])
    if not spans:
        return duration_s
    gaps = [spans[0][0]]
    previous_end = spans[0][1]
    for start, end in spans[1:]:
        if start > previous_end:
            gaps.append(start - previous_end)
        previous_end = max(previous_end, end)
    gaps.append(max(0.0, duration_s - previous_end))
    return max(gaps)


def _asr_word_to_record(word: dict[str, Any], model: str) -> dict[str, Any]:
    return {
        "text": word.get("text", ""),
        "start": word.get("start", 0.0),
        "end": word.get("end", 0.0),
        "source": "stable_ts",
        "heard": True,
    }


def _align_stable_ts_payload(
    payload: dict[str, Any],
    tokens: list[str],
    duration_s: float,
) -> tuple[list[dict[str, Any]], float, float]:
    asr_words = [
        {"word": w.get("word", ""), "start": w.get("start", 0.0), "end": w.get("end", 0.0)}
        for w in payload.get("words", [])
    ]
    aligned, ratio = _align_tokens_to_asr(tokens, asr_words, duration_s)
    return aligned, float(ratio), _max_word_gap_s(asr_words, duration_s)


def _stable_ts_candidate(
    *,
    cache_dir: Path,
    vo_path: Path,
    vo_sha: str,
    script_sha: str,
    script_path: Path | None,
    model_name: str,
    fallback_models: list[str],
    devices: list[str],
    model_dir: Path,
    language: str,
    tokens: list[str],
    duration_s: float,
    use_prompt: bool,
    force: bool,
) -> dict[str, Any] | None:
    payload = _read_stable_ts_cached(
        cache_dir,
        vo_path,
        vo_sha,
        script_sha,
        script_path,
        model_name,
        fallback_models,
        devices,
        model_dir,
        language,
        use_prompt,
        force,
    )
    if payload is None:
        return None
    candidate: dict[str, Any] = {
        "payload": payload,
        "use_prompt": use_prompt,
        "prompt_mode": payload.get("prompt_mode") or ("prompt" if use_prompt else "noprompt"),
        "ok": False,
        "ratio": 0.0,
        "max_gap_s": float(duration_s),
        "word_times": [],
        "error": None,
    }
    if not payload.get("ok"):
        candidate["error"] = str(payload.get("error", "stable-ts failed"))
        return candidate
    try:
        aligned, ratio, gap = _align_stable_ts_payload(payload, tokens, duration_s)
    except Exception as exc:
        candidate["error"] = f"{type(exc).__name__}: {exc}"
        return candidate
    candidate.update({
        "ok": True,
        "ratio": ratio,
        "max_gap_s": gap,
        "word_times": aligned,
    })
    return candidate


def _prefer_noprompt_candidate(
    prompt_candidate: dict[str, Any],
    noprompt_candidate: dict[str, Any],
) -> bool:
    prompt_ratio = float(prompt_candidate.get("ratio", 0.0) or 0.0)
    noprompt_ratio = float(noprompt_candidate.get("ratio", 0.0) or 0.0)
    if noprompt_ratio > prompt_ratio + 0.005:
        return True
    if abs(noprompt_ratio - prompt_ratio) <= 0.005:
        return float(noprompt_candidate.get("max_gap_s", 0.0) or 0.0) < float(
            prompt_candidate.get("max_gap_s", 0.0) or 0.0
        )
    return False


def _candidate_summary(candidate: dict[str, Any] | None) -> dict[str, Any] | None:
    if candidate is None:
        return None
    payload = candidate.get("payload") or {}
    summary: dict[str, Any] = {
        "ok": bool(candidate.get("ok")),
        "prompt_mode": candidate.get("prompt_mode"),
        "model": payload.get("model"),
        "device": payload.get("device"),
        "word_count": len(payload.get("words", [])) if payload else 0,
        "cache_hit": bool(payload.get("cache_hit", False)),
    }
    if candidate.get("ok"):
        summary["alignment_ratio"] = round(float(candidate.get("ratio", 0.0)), 4)
        summary["max_word_gap_s"] = round(float(candidate.get("max_gap_s", 0.0)), 4)
    elif candidate.get("error"):
        summary["error"] = candidate.get("error")
    return summary


def build_caption_timing(
    *,
    series: str,
    episode: str,
    vo_path: Path,
    script_text: str,
    style: dict[str, Any],
    cache_path: Path,
    script_path: Path | None = None,
    caption_rules: dict[str, Any] | None = None,
    force: bool = False,
    force_stable_ts: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Build or reuse caption timing. Returns (timing_dict, cache_info)."""
    timing_cfg = style.get("timing", {})
    requested_backend = (
        "stable_ts"
        if force_stable_ts
        else str(timing_cfg.get("backend", "ffmpeg_silence")).strip().lower()
    )
    prefer_stable = requested_backend in {"stable_ts", "stable-ts"}
    model_name = str(timing_cfg.get("stable_ts_model", "base"))
    vo_sha = sha256_file(vo_path)
    resolved_script_path = script_path or (Path(vo_path).parent / f"{episode}.txt")
    if resolved_script_path is not None and not resolved_script_path.exists():
        resolved_script_path = None
    script_sha = (
        sha256_file(resolved_script_path)
        if resolved_script_path is not None
        else hashlib.sha256(script_text.encode("utf-8")).hexdigest()
    )
    fallback_models = [str(m) for m in timing_cfg.get("stable_ts_fallback_models", ["base"])]
    devices = [str(d) for d in timing_cfg.get("stable_ts_devices", ["cuda", "cpu"])]
    model_dir = (Path(__file__).resolve().parents[1] / str(timing_cfg.get("stable_ts_model_dir", ".models/whisper"))).resolve()
    language = str(timing_cfg.get("stable_ts_language", "")).strip()
    cache_key = {
        "vo_sha256": vo_sha,
        "script_sha256": script_sha,
        "model": model_name,
        "fallback_models": fallback_models,
        "devices": devices,
        "language": language or "auto",
        "backend_requested": requested_backend,
        "prefer_stable": prefer_stable,
        "matcher_version": ASR_MATCHER_VERSION,
        "prompt_version": SCRIPT_PROMPT_VERSION,
        "noise_db": timing_cfg.get("silence_noise_db", -32),
        "min_s": timing_cfg.get("silence_min_s", 0.22),
    }
    if cache_path.exists() and not force:
        try:
            cached = load_json(cache_path)
            if cached.get("cache_key") == cache_key and cached.get("wording_check", {}).get("ok"):
                return cached, {"cache_hit": True, "cache_path": str(cache_path)}
        except Exception:
            pass

    lines = extract_narration_lines(script_text)
    tokens = [tok for line in lines for tok in tokenize_exact(line)]
    if not tokens:
        raise TemplateError("No spoken narration text was found in the script.")
    vo_probe = probe_media(vo_path)
    duration_s = float(vo_probe["duration_s"])
    if duration_s <= 0:
        raise TemplateError(f"Voiceover has invalid duration: {vo_path}")
    backend_used = "ffmpeg_silence"
    asr_ratio: float | None = None
    asr_model_used: str | None = None
    asr_device_used: str | None = None
    asr_attempts: list[dict[str, Any]] = []
    comparison: dict[str, Any] = {}
    stable_ts_payload: dict[str, Any] | None = None
    prompt_candidate: dict[str, Any] | None = None
    noprompt_candidate: dict[str, Any] | None = None
    selected_candidate: dict[str, Any] | None = None
    prompt_fallback_used = False
    prompt_fallback_reason: str | None = None
    speech_info: dict[str, Any] = {}
    word_times: list[dict[str, Any]]

    if prefer_stable:
        if stable_ts_available() or _venv_python() is not None:
            can_prompt = resolved_script_path is not None and resolved_script_path.exists()
            if can_prompt:
                prompt_candidate = _stable_ts_candidate(
                    cache_dir=cache_path.parent,
                    vo_path=vo_path,
                    vo_sha=vo_sha,
                    script_sha=script_sha,
                    script_path=resolved_script_path,
                    model_name=model_name,
                    fallback_models=fallback_models,
                    devices=devices,
                    model_dir=model_dir,
                    language=language,
                    tokens=tokens,
                    duration_s=duration_s,
                    use_prompt=True,
                    force=force,
                )
                if prompt_candidate and prompt_candidate.get("ok"):
                    reasons: list[str] = []
                    prompt_ratio = float(prompt_candidate.get("ratio", 0.0) or 0.0)
                    prompt_gap = float(prompt_candidate.get("max_gap_s", 0.0) or 0.0)
                    if prompt_ratio < ASR_PROMPT_ACCEPT_RATIO:
                        reasons.append(
                            f"alignment {prompt_ratio:.4f} < {ASR_PROMPT_ACCEPT_RATIO:.2f}"
                        )
                    if prompt_gap > ASR_MAX_PROMPT_GAP_S:
                        reasons.append(
                            f"max ASR gap {prompt_gap:.2f}s > {ASR_MAX_PROMPT_GAP_S:.1f}s"
                        )
                    if reasons:
                        prompt_fallback_reason = "; ".join(reasons)
                        noprompt_candidate = _stable_ts_candidate(
                            cache_dir=cache_path.parent,
                            vo_path=vo_path,
                            vo_sha=vo_sha,
                            script_sha=script_sha,
                            script_path=resolved_script_path,
                            model_name=model_name,
                            fallback_models=fallback_models,
                            devices=devices,
                            model_dir=model_dir,
                            language=language,
                            tokens=tokens,
                            duration_s=duration_s,
                            use_prompt=False,
                            force=force,
                        )
                        if (
                            noprompt_candidate
                            and noprompt_candidate.get("ok")
                            and _prefer_noprompt_candidate(prompt_candidate, noprompt_candidate)
                        ):
                            selected_candidate = noprompt_candidate
                            prompt_fallback_used = True
                        else:
                            selected_candidate = prompt_candidate
                    else:
                        selected_candidate = prompt_candidate
                else:
                    prompt_fallback_reason = (
                        str(prompt_candidate.get("error"))
                        if prompt_candidate and prompt_candidate.get("error")
                        else "prompted ASR unavailable"
                    )
                    noprompt_candidate = _stable_ts_candidate(
                        cache_dir=cache_path.parent,
                        vo_path=vo_path,
                        vo_sha=vo_sha,
                        script_sha=script_sha,
                        script_path=resolved_script_path,
                        model_name=model_name,
                        fallback_models=fallback_models,
                        devices=devices,
                        model_dir=model_dir,
                        language=language,
                        tokens=tokens,
                        duration_s=duration_s,
                        use_prompt=False,
                        force=force,
                    )
                    if noprompt_candidate and noprompt_candidate.get("ok"):
                        selected_candidate = noprompt_candidate
                        prompt_fallback_used = True
                    else:
                        selected_candidate = prompt_candidate or noprompt_candidate
            else:
                noprompt_candidate = _stable_ts_candidate(
                    cache_dir=cache_path.parent,
                    vo_path=vo_path,
                    vo_sha=vo_sha,
                    script_sha=script_sha,
                    script_path=resolved_script_path,
                    model_name=model_name,
                    fallback_models=fallback_models,
                    devices=devices,
                    model_dir=model_dir,
                    language=language,
                    tokens=tokens,
                    duration_s=duration_s,
                    use_prompt=False,
                    force=force,
                )
                selected_candidate = noprompt_candidate

            if selected_candidate is not None:
                stable_ts_payload = selected_candidate.get("payload") or {}
                asr_attempts = list(stable_ts_payload.get("attempts", []))
                if selected_candidate.get("ok"):
                    asr_model_used = str(stable_ts_payload.get("model", model_name))
                    asr_device_used = str(stable_ts_payload.get("device", "unknown"))
                    word_times = list(selected_candidate.get("word_times", []))
                    asr_ratio = float(selected_candidate.get("ratio", 0.0) or 0.0)
                    backend_used = "stable_ts"
                else:
                    speech_info["stable_ts_error"] = str(
                        selected_candidate.get("error") or "stable-ts failed"
                    )
                    word_times = []
            else:
                speech_info["stable_ts_available"] = False
                word_times = []
        else:
            speech_info["stable_ts_available"] = False
            word_times = []
    else:
        word_times = []
        speech_info["stable_ts_available"] = stable_ts_available()

    if not word_times:
        speech_info = {
            **speech_info,
            **detect_speech_intervals(
                vo_path,
                duration_s,
                noise_db=float(timing_cfg.get("silence_noise_db", -32)),
                min_silence_s=float(timing_cfg.get("silence_min_s", 0.22)),
            ),
        }
        word_times = _align_tokens_to_intervals(tokens, speech_info["speech_intervals"])
        backend_used = "ffmpeg_silence"

    # Compare backends when both are present. Captions always keep script wording.
    whisperx_available = importlib.util.find_spec("whisperx") is not None
    if backend_used == "stable_ts":
        comparison["stable_ts"] = {
            "available": True,
            "selected": True,
            "model": asr_model_used,
            "device": asr_device_used,
            "alignment_ratio": round(float(asr_ratio or 0.0), 4),
            "prompt_mode": (stable_ts_payload or {}).get("prompt_mode"),
            "prompt_fallback_used": prompt_fallback_used,
            "prompt_fallback_reason": prompt_fallback_reason,
            "word_count": len((stable_ts_payload or {}).get("words", [])),
            "max_word_gap_s": (
                round(float(selected_candidate.get("max_gap_s", 0.0)), 4)
                if selected_candidate
                else None
            ),
            "prompt": _candidate_summary(prompt_candidate),
            "noprompt": _candidate_summary(noprompt_candidate),
        }
    else:
        comparison["stable_ts"] = {
            "available": bool(stable_ts_payload and stable_ts_payload.get("ok")),
            "selected": False,
            "error": speech_info.get("stable_ts_error", "unavailable"),
            "attempts": asr_attempts,
            "prompt_fallback_used": prompt_fallback_used,
            "prompt_fallback_reason": prompt_fallback_reason,
            "prompt": _candidate_summary(prompt_candidate),
            "noprompt": _candidate_summary(noprompt_candidate),
        }
    comparison["whisperx"] = {
        "available": whisperx_available,
        "selected": False,
        "note": "WhisperX not installed; install only after approval." if not whisperx_available else "Available but not selected.",
    }
    comparison["ffmpeg_silence"] = {
        "available": True,
        "selected": backend_used == "ffmpeg_silence",
    }

    phrases = _build_phrase_records(
        lines,
        word_times,
        style,
        caption_rules=caption_rules,
    )
    _enforce_caption_gaps(
        phrases,
        float(timing_cfg.get("default_gap_to_next_s", 0.12)),
        float(timing_cfg.get("min_phrase_duration_s", 0.30)),
    )

    # Build explicit chunk + word starts from exact phrase spans using syllable weights.
    for phrase in phrases:
        chunks = phrase["chunks"]
        chunk_weights = [
            sum(spoken_weight(word["text"]) for word in chunk) for chunk in chunks
        ]
        total_chunk_weight = sum(chunk_weights) or 1.0
        chunk_start = phrase["start"]
        span = max(0.0, phrase["end"] - phrase["start"])
        cursor = 0
        for chunk_idx, (chunk, chunk_weight) in enumerate(zip(chunks, chunk_weights)):
            chunk_end = phrase["end"] if chunk_idx == len(chunks) - 1 else chunk_start + span * (chunk_weight / total_chunk_weight)
            word_weights = [spoken_weight(word["text"]) for word in chunk]
            total_word_weight = sum(word_weights) or 1.0
            reveal_span = max(0.0, (chunk_end - chunk_start) * 0.82)
            consumed = 0.0
            for word, weight in zip(chunk, word_weights):
                word["start"] = round(chunk_start + reveal_span * (consumed / total_word_weight), 4)
                consumed += weight
                word["end"] = round(chunk_end, 4)
            chunk_end = round(chunk_end, 4)
            for word in chunk:
                word["chunk_end"] = chunk_end
            chunk_start = chunk_end
            cursor += len(chunk)
        phrase["start"] = round(phrase["start"], 4)
        phrase["end"] = round(phrase["end"], 4)

    unheard_words = [
        {
            "text": item.get("text", ""),
            "start": item.get("start"),
            "end": item.get("end"),
            "source": item.get("source"),
            **({"similarity": item["similarity"]} if "similarity" in item else {}),
            **({"asr_word": item["asr_word"]} if "asr_word" in item else {}),
        }
        for phrase in phrases
        for item in phrase.get("word_times", [])
        if item.get("heard") is False
    ]
    low_confidence_words = [
        {
            "text": item.get("text", ""),
            "start": item.get("start"),
            "end": item.get("end"),
            "similarity": item.get("similarity"),
            "asr_word": item.get("asr_word"),
        }
        for phrase in phrases
        for item in phrase.get("word_times", [])
        if item.get("heard") is True
        and item.get("similarity") is not None
        and float(item["similarity"]) < ASR_LOW_CONFIDENCE_THRESHOLD
    ]

    wording_ok, wording_message = verify_caption_wording(script_text, phrases)
    if not wording_ok:
        raise TemplateError(f"Caption wording check failed: {wording_message}")

    result = {
        "schema_version": 1,
        "series": series,
        "episode": episode,
        "cache_key": cache_key,
        "backend": backend_used,
        "backend_requested": requested_backend,
        "fallback_used": prefer_stable and backend_used != "stable_ts",
        "stable_ts_available": stable_ts_available(),
        "stable_ts_model": asr_model_used or model_name,
        "stable_ts_device": asr_device_used,
        "stable_ts_language": language or "auto",
        "stable_ts_prompt_chars": (stable_ts_payload or {}).get("prompt_chars"),
        "stable_ts_prompt_sha256": (stable_ts_payload or {}).get("prompt_sha256"),
        "stable_ts_prompt_mode": (stable_ts_payload or {}).get("prompt_mode"),
        "stable_ts_prompt_fallback_used": prompt_fallback_used,
        "stable_ts_prompt_fallback_reason": prompt_fallback_reason,
        "stable_ts_word_count": len((stable_ts_payload or {}).get("words", [])) if stable_ts_payload else None,
        "stable_ts_prompt_alignment_ratio": (
            round(float(prompt_candidate.get("ratio", 0.0)), 4)
            if prompt_candidate and prompt_candidate.get("ok")
            else None
        ),
        "stable_ts_noprompt_alignment_ratio": (
            round(float(noprompt_candidate.get("ratio", 0.0)), 4)
            if noprompt_candidate and noprompt_candidate.get("ok")
            else None
        ),
        "stable_ts_attempts": asr_attempts,
        "backend_comparison": comparison,
        "asr_alignment_ratio": asr_ratio,
        "matched_word_count": len(tokens) - len(unheard_words),
        "vo": {
            "path": str(vo_path),
            "sha256": vo_sha,
            "duration_s": round(duration_s, 6),
            "sample_rate": (vo_probe["streams"][0].get("sample_rate") if vo_probe["streams"] else None),
            "channels": (vo_probe["streams"][0].get("channels") if vo_probe["streams"] else None),
        },
        "speech_intervals": speech_info.get("speech_intervals", []),
        "silences": speech_info.get("silences", []),
        "phrases": phrases,
        "unheard_words": unheard_words,
        "unheard_word_count": len(unheard_words),
        "low_confidence_words": low_confidence_words,
        "low_confidence_word_count": len(low_confidence_words),
        "wording_check": {"ok": wording_ok, "message": wording_message, "word_count": len(tokens)},
        "notes": speech_info,
    }
    write_json(cache_path, result)
    return result, {"cache_hit": False, "cache_path": str(cache_path)}
