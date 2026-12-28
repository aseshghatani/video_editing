from __future__ import annotations

import json
import shutil
from pathlib import Path

from .config import load_json
from .paths import (
    SERIES_ROOT,
    TEMPLATES_ROOT,
    TemplateError,
    episode_dir,
    raw_script_path,
    raw_voiceover_path,
    series_dir,
    validate_slug,
    write_json,
)


def new_series(series_name: str, display_name: str | None = None) -> Path:
    slug = validate_slug(series_name, "series name")
    target = SERIES_ROOT / slug
    if target.exists():
        raise TemplateError(f"Series '{slug}' already exists at {target}; it was not changed.")
    template = TEMPLATES_ROOT / "base"
    if not template.is_dir():
        raise TemplateError(f"Base template missing: {template}")
    shutil.copytree(template, target)
    for relative in [
        "fonts",
        "shared/music",
        "shared/sfx",
        "shared/overlays",
        "characters",
        "raw",
        "episodes",
    ]:
        (target / relative).mkdir(parents=True, exist_ok=True)

    title = display_name.strip() if display_name and display_name.strip() else " ".join(
        part.capitalize() for part in slug.split("-")
    )
    style_path = target / "style.json"
    style = load_json(style_path)
    style["series_slug"] = slug
    style["title"] = title
    if "layout" not in style:
        style["layout"] = {
            "orientation": "landscape",
            "confirmation_status": "confirmed",
            "note": "This channel template is confirmed at 1920x1080 landscape.",
        }
    write_json(style_path, style)

    registry_path = target / "characters.json"
    registry = load_json(registry_path)
    registry["series"] = slug
    write_json(registry_path, registry)

    replacements = {
        "<series-slug>": slug,
        "<SERIES NAME>": title,
        "<SERIES SLUG>": slug,
    }
    for doc_name in ["characters.md", "locations.md", "story-so-far.md"]:
        path = target / doc_name
        text = path.read_text(encoding="utf-8")
        for old, new in replacements.items():
            text = text.replace(old, new)
        path.write_text(text, encoding="utf-8")
    return target


def new_episode(series: str, episode: str) -> Path:
    ep = validate_slug(episode, "episode name")
    series_root = series_dir(series)
    target = episode_dir(series, ep, must_exist=False)
    if target.exists():
        raise TemplateError(f"Episode '{ep}' already exists at {target}; it was not changed.")
    (target / "assets").mkdir(parents=True)
    (target / "generated").mkdir(parents=True)
    script_path = raw_script_path(series, ep)
    vo_path = raw_voiceover_path(series, ep)
    print(f"Created {target}")
    print(f"Expected raw script (read-only):    {script_path}")
    print(f"Expected raw voiceover (read-only): {vo_path}")
    if not script_path.exists() or not vo_path.exists():
        print("Raw inputs are not both present yet. Place them in raw/; this command does not modify raw/.")
    return target
