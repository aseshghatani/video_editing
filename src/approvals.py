from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from .config import load_character_registry, sha256_file
from .paths import (
    TemplateError,
    episode_dir,
    generated_dir,
    load_json,
    series_dir,
    storyboard_path,
    write_json,
)


def _insert_episode_summary(markdown: str, heading: str, body: str) -> str:
    if heading in markdown:
        return markdown
    marker = "## Approved episodes"
    if marker in markdown:
        before, after = markdown.split(marker, 1)
        return before + marker + "\n\n" + heading + "\n\n" + body + "\n" + after
    return markdown.rstrip() + "\n\n" + heading + "\n\n" + body + "\n"


def approve_episode(series: str, episode: str, version: str = "output") -> dict[str, object]:
    sb_path = storyboard_path(series, episode)
    if not sb_path.exists():
        raise TemplateError(f"Approved storyboard not found: {sb_path}")
    storyboard = load_json(sb_path)
    if storyboard.get("approval", {}).get("status") != "approved":
        raise TemplateError("Storyboard is not approved yet; run approve-storyboard first.")
    stem = Path(version).stem
    output_path = generated_dir(series, episode) / f"{stem}.mp4"
    if not output_path.exists():
        raise TemplateError(f"Cannot approve missing output file: {output_path}")

    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    digest = sha256_file(output_path)
    storyboard["approval"].update(
        {
            "episode_approved_at": now,
            "approved_output": str(output_path),
            "approved_output_sha256": digest,
        }
    )
    write_json(sb_path, storyboard)

    # Update story-so-far.md.
    series_root = series_dir(series)
    story_path = series_root / "story-so-far.md"
    story_text = story_path.read_text(encoding="utf-8")
    title = storyboard.get("title") or episode
    summary = storyboard.get("summary") or "Episode approved by the user."
    heading = f"### {episode.upper()} — {title}"
    body = summary.strip() + f"\n\n- Approved output: `{output_path.name}`\n- SHA-256: `{digest}`"
    story_path.write_text(_insert_episode_summary(story_text, heading, body), encoding="utf-8")

    # Update machine-readable character status.
    registry_path = series_root / "characters.json"
    registry = load_character_registry(series)
    updates = storyboard.get("character_status_updates", {})
    changed: list[str] = []
    for char_id, new_status in updates.items():
        for entry in registry.get("characters", []):
            if entry.get("id") == char_id:
                entry["current_status"] = new_status
                entry.setdefault("status_history", []).append(
                    {"episode": episode, "version": stem, "status": new_status, "date": now}
                )
                changed.append(char_id)
                break
    write_json(registry_path, registry)

    # Append human-readable status note.
    chars_md = series_root / "characters.md"
    if changed:
        md = chars_md.read_text(encoding="utf-8")
        marker = "## Status updates"
        if marker not in md:
            md = md.rstrip() + "\n\n" + marker + "\n"
        for char_id in changed:
            line = f"- **{episode.upper()} ({stem})** — `{char_id}`: {updates[char_id]}"
            if line not in md:
                md = md.rstrip() + "\n" + line + "\n"
        chars_md.write_text(md, encoding="utf-8")

    return {
        "series": series,
        "episode": episode,
        "version": stem,
        "output": str(output_path),
        "sha256": digest,
        "characters_updated": changed,
    }
