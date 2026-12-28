from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any


PROMPT_VERSION = 1
PROMPT_MAX_CHARS = 900


def _build_initial_prompt(script_path: str | None) -> str:
    if not script_path:
        return ""
    path = Path(script_path)
    if not path.exists():
        return ""
    text = path.read_text(encoding="utf-8", errors="replace")
    text = re.sub(r"\[[^\]]*\]", " ", text)
    text = re.sub(r"\*\*|__", "", text)
    lines: list[str] = []
    for raw_line in text.replace("\r\n", "\n").split("\n"):
        line = raw_line.strip()
        if not line or line.startswith("#") or line.startswith("|") or line.startswith("```"):
            continue
        line = re.sub(r"^\s*[-*]\s+", "", line)
        line = re.sub(
            r"^\s*(?:NARRATION|NARRATOR|VOICEOVER|VO|SERIES OUTRO CTA)\s*[:：]\s*",
            "",
            line,
            flags=re.IGNORECASE,
        )
        line = line.strip("*_ ")
        if line and re.search(r"\w", line):
            lines.append(line)
    clean = " ".join(" ".join(lines).split())
    if len(clean) > PROMPT_MAX_CHARS:
        cut = clean[:PROMPT_MAX_CHARS]
        clean = cut.rsplit(" ", 1)[0] if " " in cut else cut
    return clean.strip()


def _extract_words(result: Any) -> list[dict[str, Any]]:
    raw_words: list[Any] = []
    if hasattr(result, "all_words"):
        raw_words = list(result.all_words())
    else:
        for segment in getattr(result, "segments", []):
            raw_words.extend(getattr(segment, "words", []) or [])
    words: list[dict[str, Any]] = []
    for item in raw_words:
        if isinstance(item, dict):
            word = item.get("word", item.get("text"))
            start = item.get("start")
            end = item.get("end")
        else:
            word = getattr(item, "word", None) or getattr(item, "text", None)
            start = getattr(item, "start", None)
            end = getattr(item, "end", None)
        if word is None or start is None or end is None:
            continue
        words.append({"word": str(word), "start": float(start), "end": float(end)})
    return words


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--audio", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--models", default="small,base")
    parser.add_argument("--devices", default="cuda,cpu")
    parser.add_argument("--model-dir", default=".models/whisper")
    parser.add_argument("--script", default="")
    parser.add_argument("--language", default="")
    args = parser.parse_args(argv)

    models = [m.strip() for m in args.models.split(",") if m.strip()]
    devices = [d.strip() for d in args.devices.split(",") if d.strip()]
    prompt = _build_initial_prompt(args.script or None)
    language = args.language.strip() or None
    attempts: list[dict[str, Any]] = []

    try:
        import torch  # type: ignore
        import stable_whisper  # type: ignore
    except Exception as exc:
        payload = {"ok": False, "error": f"stable-ts import failed: {exc}", "attempts": attempts}
        Path(args.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        return 1

    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    model_dir = Path(args.model_dir)
    model_dir.mkdir(parents=True, exist_ok=True)

    for device in devices:
        if device == "cuda" and not torch.cuda.is_available():
            attempts.append({"model": None, "device": device, "ok": False, "error": "CUDA unavailable"})
            continue
        for model_name in models:
            entry: dict[str, Any] = {"model": model_name, "device": device, "ok": False}
            try:
                model = stable_whisper.load_model(model_name, device=device, download_root=str(model_dir))
                result = model.transcribe(
                    args.audio,
                    word_timestamps=True,
                    verbose=False,
                    initial_prompt=prompt or None,
                    language=language,
                )
                words = _extract_words(result)
                if not words:
                    raise RuntimeError("stable-ts returned no word timestamps")
                entry["ok"] = True
                entry["word_count"] = len(words)
                attempts.append(entry)
                payload = {
                    "ok": True,
                    "backend": "stable_ts",
                    "model": model_name,
                    "device": device,
                    "cuda_available": bool(torch.cuda.is_available()),
                    "torch_version": getattr(torch, "__version__", None),
                    "prompt_version": PROMPT_VERSION,
                    "prompt_chars": len(prompt),
                    "prompt_sha256": hashlib.sha256(prompt.encode("utf-8")).hexdigest() if prompt else None,
                    "language": language or "auto",
                    "words": words,
                    "attempts": attempts,
                }
                Path(args.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
                return 0
            except Exception as exc:
                entry["error"] = f"{type(exc).__name__}: {exc}"
                attempts.append(entry)
                try:
                    if device == "cuda":
                        torch.cuda.empty_cache()
                except Exception:
                    pass
                continue

    payload = {"ok": False, "error": "All stable-ts model/device attempts failed", "attempts": attempts}
    Path(args.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
