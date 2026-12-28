from __future__ import annotations

import json
import math
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import character_by_id, load_character_registry
from .legacy_ep01 import ACCEPTED_SCRIPT_SHA256, ACCEPTED_VO_SHA256, build_legacy_ep01_storyboard
from .paths import (
    TemplateError,
    draft_storyboard_path,
    load_json,
    raw_script_path,
    raw_voiceover_path,
    storyboard_path,
    write_json,
)
from .config import sha256_file
from .script_utils import detect_characters, extract_narration_lines, verify_caption_wording


SUPPORTED_SCENES = {
    "bungalow_exterior",
    "character_portrait",
    "four_figures",
    "bedroom_four_beds",
    "doorway_chappals",
    "verandah_bell",
    "verandah_five_cups",
    "verandah_single_cup",
    "compose",
}

APPROVED_VISUAL_STATUSES = {"approved", "partial_only"}


def is_legacy_ep01(series: str, episode: str, script_path: Path, vo_path: Path) -> bool:
    return (
        series == "dhundh-ki-pukaar"
        and episode == "ep01"
        and script_path.exists()
        and vo_path.exists()
        and sha256_file(script_path) == ACCEPTED_SCRIPT_SHA256
        and sha256_file(vo_path) == ACCEPTED_VO_SHA256
    )


def _infer_visual(
    shot_text: str,
    characters: list[str],
    narrator_id: str | None = None,
    previous_character: str | None = None,
) -> dict[str, Any]:
    lower = shot_text.lower()
    if any(word in lower for word in ("paanch cup", "five cup", "5 cup", "cup rakhte", "five red tea")):
        return {"suggested_component": "verandah_five_cups", "description": "Count reveal with five red tea cups on the verandah rail."}
    if any(word in lower for word in ("ghanti", "bell")):
        return {"suggested_component": "verandah_bell", "description": "Hanging estate bell on the verandah."}
    if any(word in lower for word in ("bistar", "bed")):
        return {"suggested_component": "bedroom_four_beds", "description": "Overhead bed-count tableau."}
    if any(word in lower for word in ("chappal", "slipper")):
        return {"suggested_component": "doorway_chappals", "description": "Doorway slipper-count tableau."}
    if any(word in lower for word in ("bungalow", "ghar", "house")):
        return {"suggested_component": "bungalow_exterior", "description": "Bungalow exterior establishing view."}
    if any(word in lower for word in ("dhundh", "kohra", "fog")) and any(word in lower for word in ("ginti", "count", "gin")):
        return {
            "suggested_component": "verandah_single_cup",
            "stage": 2,
            "dry": True,
            "eye_alpha": 1.0,
            "description": "Fog-and-count threat beat: dry cup with watching eyes.",
        }
    if any(word in lower for word in ("chaar log", "four people", "four figures", "four survivors")):
        return {
            "suggested_component": "four_figures",
            "number_badges": True,
            "description": "Four-figure count tableau.",
        }
    if any(word in lower for word in ("cup", "chai", "tea")):
        return {"suggested_component": "verandah_single_cup", "description": "Single-cup verandah insert with fog/silhouette potential."}
    if "verandah" in lower:
        return {"suggested_component": "bungalow_exterior", "description": "Bungalow exterior establishing view."}
    if len(characters) == 1:
        return {"suggested_component": "character_portrait", "character": characters[0], "description": f"Portrait beat for {characters[0]}."}
    if len(characters) > 1:
        return {"suggested_component": "needs_new_component", "description": "Multi-character composition needed for this beat."}
    if previous_character and any(word in lower for word in ("unhone", "usne", "kahi", "bola", "said", "told")):
        return {
            "suggested_component": "character_portrait",
            "character": previous_character,
            "closeup": True,
            "description": f"Close-up portrait lead-in for {previous_character}.",
        }
    if narrator_id and re.search(r"\b(main|meri|mera|mere|mujhe)\b", lower):
        return {"suggested_component": "character_portrait", "character": narrator_id, "description": f"Narrator portrait beat for {narrator_id}."}
    return {"suggested_component": "needs_new_component", "description": "New visual component or composition needed for this beat."}


def _mentioned_characters(text: str, registry: dict[str, Any], known_ids: list[str]) -> list[str]:
    lower = text.lower()
    positions: list[tuple[int, str]] = []
    for entry in registry.get("characters", []):
        cid = str(entry.get("id", ""))
        if cid not in known_ids:
            continue
        names = [cid, str(entry.get("display_name", "")), *[str(a) for a in entry.get("aliases", [])]]
        hits = [lower.find(name.lower()) for name in names if name and lower.find(name.lower()) >= 0]
        if hits:
            positions.append((min(hits), cid))
    positions.sort(key=lambda item: (item[0], item[1]))
    return [cid for _, cid in positions]


def _group_phrases_into_shots(
    phrases: list[dict[str, Any]],
    script_lines: list[str],
    duration_s: float,
    max_shot_s: float = 3.0,
) -> list[dict[str, Any]]:
    if not phrases:
        return []
    groups: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for phrase in phrases:
        candidate_duration = phrase["end"] - (current[0]["start"] if current else phrase["start"])
        if current and candidate_duration > max_shot_s:
            groups.append(current)
            current = [phrase]
        else:
            current.append(phrase)
    if current:
        groups.append(current)

    shots: list[dict[str, Any]] = []
    for index, group in enumerate(groups):
        start = 0.0 if index == 0 else round(group[0]["start"], 4)
        end = round(duration_s, 4) if index == len(groups) - 1 else round(group[-1]["end"], 4)
        if index + 1 < len(groups):
            next_start = groups[index + 1][0]["start"]
            end = round(max(end, min(next_start, duration_s)), 4)
        shots.append({"start": start, "end": end, "phrases": group})
    return shots


def build_generic_storyboard(
    *,
    series: str,
    episode: str,
    script_path: Path,
    vo_path: Path,
    script_text: str,
    style: dict[str, Any],
    timing: dict[str, Any],
    registry: dict[str, Any],
    caption_cache_path: Path,
) -> dict[str, Any]:
    detection = detect_characters(script_text, registry)
    known_ids = [entry["id"] for entry in detection["known"]]
    narrator_id = next(
        (
            str(entry["id"])
            for entry in registry.get("characters", [])
            if "narrator" in str(entry.get("role", "")).lower()
            or "protagonist" in str(entry.get("role", "")).lower()
        ),
        None,
    )
    duration_s = float(timing["vo"]["duration_s"])
    lines = extract_narration_lines(script_text)
    phrase_shots = _group_phrases_into_shots(timing["phrases"], lines, duration_s)
    shots: list[dict[str, Any]] = []
    new_visuals: list[dict[str, Any]] = []
    previous_character: str | None = None
    for index, plan in enumerate(phrase_shots):
        shot_id = f"S{index + 1:02d}"
        excerpt = " ".join(" ".join(p["tokens"]) for p in plan["phrases"])
        chars_here = _mentioned_characters(excerpt, registry, known_ids)
        visual = _infer_visual(
            excerpt,
            chars_here,
            narrator_id=narrator_id,
            previous_character=previous_character,
        )
        if len(chars_here) == 1:
            visual["character"] = chars_here[0]
        if visual.get("character"):
            previous_character = str(visual["character"])
        elif chars_here:
            previous_character = chars_here[-1]
        scene_type = "compose" if visual["suggested_component"] in SUPPORTED_SCENES else "needs_coding"
        scene = {"type": scene_type, "params": visual}
        if scene_type == "compose":
            scene["characters"] = chars_here
        else:
            new_visuals.append({"shot": shot_id, **visual, "script_excerpt": excerpt})
        shots.append(
            {
                "id": shot_id,
                "start": plan["start"],
                "end": plan["end"],
                "summary": excerpt[:180] + ("…" if len(excerpt) > 180 else ""),
                "scene": scene,
                "camera": {"zoom_from": 1.0, "zoom_to": 1.035, "cx": 0.5, "cy": 0.53, "easing": "smoothstep"},
                "transition_in": "fade_in" if index == 0 else "hard_cut",
                "transition_out": "fade_out" if index == len(phrase_shots) - 1 else "hard_cut",
                "visual_note": visual["description"],
            }
        )

    episode_num = re.search(r"(\d+)", episode)
    part_label = f"PART {int(episode_num.group(1)):02d}" if episode_num else "NEW STORY"
    overlays = [
        {
            "type": "serial_bug", "start": 0.30, "end": max(0.31, duration_s - 0.45),
            "fade_in_s": 0.25, "fade_out_s": 0.35,
            "pill": part_label, "title": f"  {style.get('title', series).upper()}",
            "y": int(style.get("layout", {}).get("serial_bug_y", 38)),
        },
        {"type": "fade_in", "start": 0.0, "end": 0.20},
        {"type": "fade_out", "start": max(0.0, duration_s - 0.35), "end": duration_s},
    ]
    characters = []
    for entry in detection["known"]:
        characters.append({"id": entry["id"], "visual_status": entry["visual_status"], "mentions": entry["mentions"]})
    for entry in detection["new"]:
        characters.append({"id": entry["name"], "display_name": entry["name"], "visual_status": "unapproved", "source": entry["source"]})

    script_sha = sha256_file(script_path)
    vo_sha = sha256_file(vo_path)
    return {
        "schema_version": 1,
        "series": series,
        "episode": episode,
        "title": f"{style.get('title', series)} — {episode}",
        "summary": "",
        "approval": {"status": "draft", "approved_at": None, "approved_by": None},
        "orientation_confirmed": style.get("layout", {}).get("confirmation_status") == "confirmed",
        "timing": {
            "mode": "follow_voiceover",
            "duration_s": round(duration_s, 6),
            "fps": int(style["resolution"]["fps"]),
            "script_path": f"raw/{episode}.txt",
            "vo_path": f"raw/{episode}.mp3",
            "script_sha256": script_sha,
            "vo_sha256": vo_sha,
            "caption_source": timing["backend"],
            "asr_model": timing.get("stable_ts_model"),
            "asr_device": timing.get("stable_ts_device"),
            "unheard_words": timing.get("unheard_words", []),
            "unheard_word_count": int(timing.get("unheard_word_count", 0)),
            "caption_cache": str(caption_cache_path.name),
        },
        "characters": characters,
        "shots": shots,
        "overlays": overlays,
        "captions": timing["phrases"],
        "caption_rules": {
            "max_words_per_chunk": int(style.get("captions", {}).get("max_words_per_chunk", 4)),
            "wording_source": f"raw/{episode}.txt",
            "preserve_exact_script_tokens": True,
        },
        "audio": {
            "mode": "follow_voiceover",
            "duration_s": round(duration_s, 6),
            "vo_path": f"raw/{episode}.mp3",
            "tempo": 1.0,
            "cues": [],
        },
        "new_visuals_needed": new_visuals,
        "visual_components_used": sorted({s["scene"]["type"] for s in shots}),
    }


def create_draft_storyboard(
    *,
    series: str,
    episode: str,
    script_path: Path,
    vo_path: Path,
    script_text: str,
    style: dict[str, Any],
    registry: dict[str, Any],
    timing: dict[str, Any] | None,
    caption_cache_path: Path,
    output_path: Path | None = None,
) -> tuple[dict[str, Any], Path]:
    if is_legacy_ep01(series, episode, script_path, vo_path):
        storyboard = build_legacy_ep01_storyboard(
            script_sha256=sha256_file(script_path),
            vo_sha256=sha256_file(vo_path),
            script_path=f"raw/{episode}.txt",
            vo_path=f"raw/{episode}.mp3",
            orientation_confirmed=style.get("layout", {}).get("confirmation_status") == "confirmed",
        )
    else:
        if timing is None:
            raise TemplateError("Caption timing is required to draft a non-legacy storyboard.")
        storyboard = build_generic_storyboard(
            series=series,
            episode=episode,
            script_path=script_path,
            vo_path=vo_path,
            script_text=script_text,
            style=style,
            timing=timing,
            registry=registry,
            caption_cache_path=caption_cache_path,
        )
    destination = output_path or draft_storyboard_path(series, episode)
    write_json(destination, storyboard)
    write_storyboard_overview(storyboard, destination.with_suffix(".md"))
    return storyboard, destination


def write_storyboard_overview(storyboard: dict[str, Any], path: Path) -> None:
    lines: list[str] = []
    lines.append(f"# Storyboard Draft — {storyboard.get('series')} / {storyboard.get('episode')}")
    lines.append("")
    lines.append(f"**Status:** {storyboard.get('approval', {}).get('status', 'draft')}  ")
    lines.append(f"**Orientation confirmed:** {storyboard.get('orientation_confirmed', False)}  ")
    timing = storyboard.get("timing", {})
    lines.append(f"**Duration:** {timing.get('duration_s')} s at {timing.get('fps', 30)} fps  ")
    lines.append(f"**Timing mode:** {timing.get('mode')}  ")
    lines.append(f"**Caption source:** {timing.get('caption_source')}")
    lines.append("")
    lines.append("## Characters")
    for entry in storyboard.get("characters", []):
        lines.append(f"- `{entry.get('id')}` — visual status: `{entry.get('visual_status', 'unknown')}`")
    lines.append("")
    lines.append("## New visuals needing coding")
    new_visuals = storyboard.get("new_visuals_needed", [])
    if new_visuals:
        for item in new_visuals:
            lines.append(f"- **{item.get('shot', '?')}:** {item.get('suggested_component', '?')} — {item.get('description', '')}")
    else:
        lines.append("- None for this episode.")
    lines.append("")
    lines.append("## Shot table")
    lines.append("")
    lines.append("| Shot | Time | Scene / component | Camera | Overlays / events | Visual note |")
    lines.append("|---|---|---|---|---|---|")
    overlays = storyboard.get("overlays", [])
    for shot in storyboard.get("shots", []):
        start, end = float(shot.get("start", 0.0)), float(shot.get("end", 0.0))
        scene = shot.get("scene", {})
        scene_label = scene.get("type", "?")
        if scene.get("character"):
            scene_label += f" ({scene['character']})"
        if scene.get("characters"):
            scene_label += " (" + ", ".join(scene["characters"]) + ")"
        cam = shot.get("camera", {})
        cam_label = f"{cam.get('zoom_from', 1.0):.3f}→{cam.get('zoom_to', 1.0):.3f}"
        if cam.get("cx") is not None:
            cam_label += f", centre {cam.get('cx')}/{cam.get('cy')}"
        shot_overlays = []
        for overlay in overlays:
            if overlay.get("start", -1) < end and overlay.get("end", -1) > start:
                label = overlay.get("type", "overlay")
                if overlay.get("text"):
                    label += f": {overlay['text']}"
                if overlay.get("title") and overlay.get("type") == "title":
                    label += f": {overlay['title']}"
                shot_overlays.append(label)
        note = str(shot.get("visual_note", "")).replace("|", "/")
        lines.append(
            f"| {shot.get('id')} | {start:.2f}–{end:.2f}s | {scene_label} | {cam_label} | {'; '.join(shot_overlays) or '—'} | {note} |"
        )
    lines.append("")
    lines.append("## Caption phrases (exact script wording)")
    lines.append("")
    for index, phrase in enumerate(storyboard.get("captions", []), start=1):
        paused = phrase.get("chunks", [])
        text = " ".join(
            word.get("text", "") if isinstance(word, dict) else str(word)
            for chunk in paused for word in chunk
        )
        lines.append(f"{index:02d}. `{phrase.get('start', 0):.2f}–{phrase.get('end', 0):.2f}s` — {text}")
    lines.append("")
    lines.append("## Audio cues")
    audio = storyboard.get("audio", {})
    lines.append(f"- Mode: `{audio.get('mode')}`; tempo: `{audio.get('tempo', 1.0)}`")
    for cue in audio.get("cues", []):
        at = cue.get("at", cue.get("start", "?"))
        lines.append(f"- {cue.get('type')} at {at}s (gain {cue.get('gain', '?')})")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _check_characters(storyboard: dict[str, Any], registry: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    by_id = character_by_id(registry)
    for entry in storyboard.get("characters", []):
        char_id = entry.get("id", "")
        if char_id not in by_id:
            problems.append(f"New/unregistered character in storyboard: {char_id or entry.get('display_name', '?')}")
            continue
        status = entry.get("visual_status") or by_id[char_id].get("visual_status", "unknown")
        if status not in APPROVED_VISUAL_STATUSES:
            problems.append(f"Character '{char_id}' has unapproved visual status: {status}")
    for shot in storyboard.get("shots", []):
        referenced = []
        if shot.get("scene", {}).get("character"):
            referenced.append(shot["scene"]["character"])
        referenced.extend(shot.get("scene", {}).get("characters", []))
        for char_id in referenced:
            if char_id not in by_id:
                problems.append(f"{shot.get('id')}: references unregistered character '{char_id}'")
            elif by_id[char_id].get("visual_status") not in APPROVED_VISUAL_STATUSES:
                problems.append(f"{shot.get('id')}: character '{char_id}' visual is not approved")
    return problems


def validate_storyboard(
    *,
    storyboard: dict[str, Any],
    script_text: str,
    registry: dict[str, Any],
    style: dict[str, Any],
    for_render: bool = False,
) -> list[str]:
    problems: list[str] = []
    if storyboard.get("schema_version") != 1:
        problems.append("schema_version must be 1")
    shots = storyboard.get("shots", [])
    if not shots:
        problems.append("storyboard has no shots")
    duration_s = float(storyboard.get("timing", {}).get("duration_s", 0.0) or 0.0)
    if duration_s <= 0:
        problems.append("timing.duration_s must be positive")
    else:
        cursor = 0.0
        tolerance = 1.0 / float(style["resolution"].get("fps", 30)) + 1e-4
        for index, shot in enumerate(shots):
            start = float(shot.get("start", -1))
            end = float(shot.get("end", -1))
            if abs(start - cursor) > tolerance:
                problems.append(f"Shot {shot.get('id', index + 1)} starts at {start}, expected {cursor:.4f}")
            if end <= start:
                problems.append(f"Shot {shot.get('id', index + 1)} has non-positive duration")
            cursor = end
        if abs(cursor - duration_s) > tolerance:
            problems.append(f"Shots end at {cursor:.4f}, expected duration {duration_s:.4f}")

    wording_ok, wording_message = verify_caption_wording(script_text, storyboard.get("captions", []))
    if not wording_ok:
        problems.append(wording_message)

    problems.extend(_check_characters(storyboard, registry))

    if storyboard.get("approval", {}).get("status") != "approved":
        problems.append("Storyboard approval.status must be 'approved'")
    if for_render:
        if storyboard.get("orientation_confirmed") is not True or style.get("layout", {}).get("confirmation_status") != "confirmed":
            problems.append("orientation must be confirmed in style.json and storyboard.json before rendering")
        for shot in shots:
            scene_type = shot.get("scene", {}).get("type")
            if scene_type not in SUPPORTED_SCENES:
                problems.append(f"Shot {shot.get('id')}: scene type '{scene_type}' needs coding or approval")
        if storyboard.get("new_visuals_needed"):
            problems.append(
                f"{len(storyboard['new_visuals_needed'])} new visual(s) still need coding: "
                + ", ".join(item.get("shot", "?") for item in storyboard["new_visuals_needed"])
            )
    return problems


def approve_storyboard_draft(series: str, episode: str) -> Path:
    draft_path = draft_storyboard_path(series, episode)
    if not draft_path.exists():
        raise TemplateError(f"No draft storyboard found at {draft_path}. Run make-video first.")
    draft = load_json(draft_path)
    script_path = raw_script_path(series, episode)
    if not script_path.exists():
        raise TemplateError(f"Raw script missing: {script_path}")
    registry = load_character_registry(series)
    # Ignore draft/approval state while checking what must be approved before promotion.
    copy = json.loads(draft_path.read_text(encoding="utf-8"))
    copy["approval"] = {"status": "approved"}
    problems = validate_storyboard(
        storyboard=copy,
        script_text=script_path.read_text(encoding="utf-8"),
        registry=registry,
        style=load_style_for_storyboard(series),
        for_render=False,
    )
    if problems:
        raise TemplateError("Cannot approve storyboard yet:\n- " + "\n- ".join(problems))
    draft["approval"] = {
        "status": "approved",
        "approved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "approved_by": "user",
    }
    if load_style_for_storyboard(series).get("layout", {}).get("confirmation_status") == "confirmed":
        draft["orientation_confirmed"] = True
    destination = storyboard_path(series, episode)
    write_json(destination, draft)
    write_storyboard_overview(draft, destination.with_suffix(".md"))
    return destination


def load_style_for_storyboard(series: str) -> dict[str, Any]:
    from .config import load_style
    return load_style(series)
