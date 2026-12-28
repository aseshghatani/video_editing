from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from .paths import TemplateError, load_json, series_dir


REQUIRED_STYLE_KEYS = {
    "resolution",
    "fonts",
    "colours",
    "captions",
    "transitions",
    "effects",
    "audio",
    "timing",
    "render",
}


def load_style(series: str) -> dict[str, Any]:
    path = series_dir(series) / "style.json"
    style = load_json(path)
    missing = sorted(REQUIRED_STYLE_KEYS - set(style))
    if missing:
        raise TemplateError(f"{path} is missing required keys: {', '.join(missing)}")
    res = style["resolution"]
    if int(res.get("fps", 0)) != 30:
        raise TemplateError(
            f"{path}: fps must be 30 for this template (found {res.get('fps')!r})."
        )
    return style


def load_character_registry(series: str) -> dict[str, Any]:
    path = series_dir(series) / "characters.json"
    if not path.exists():
        raise TemplateError(
            f"Character registry missing: {path}. Create it or run new-series again."
        )
    registry = load_json(path)
    registry.setdefault("characters", [])
    return registry


def character_by_id(registry: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {entry["id"]: entry for entry in registry.get("characters", [])}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def verify_character_assets(series: str) -> list[str]:
    """Verify approved reference-image hashes. Returns a list of problems."""
    root = series_dir(series)
    registry = load_character_registry(series)
    problems: list[str] = []
    for entry in registry.get("characters", []):
        folder = root / "characters" / entry["id"]
        approval_file = folder / "approved.json"
        if entry.get("visual_status") in {"not_created", "unknown", "partial_only"}:
            continue
        if not approval_file.exists():
            problems.append(f"{entry['id']}: missing {approval_file}")
            continue
        approval = load_json(approval_file)
        if approval.get("approved") is not True:
            problems.append(f"{entry['id']}: reference images are not approved")
            continue
        files = approval.get("files", {})
        for filename, expected in files.items():
            image_path = folder / filename
            if not image_path.exists():
                problems.append(f"{entry['id']}: missing reference image {image_path}")
                continue
            actual = sha256_file(image_path)
            if actual != str(expected).upper():
                problems.append(
                    f"{entry['id']}: {filename} hash changed (expected {expected}, got {actual})"
                )
    return problems


def orientation_status(style: dict[str, Any]) -> str:
    resolution = style["resolution"]
    width, height = int(resolution["width"]), int(resolution["height"])
    label = f"{width}x{height}"
    status = style.get("layout", {}).get("confirmation_status", "pending")
    return f"{label} ({status})"
