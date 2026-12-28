from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


TEMPLATE_ROOT = Path(__file__).resolve().parents[1]
SERIES_ROOT = TEMPLATE_ROOT / "series"
TEMPLATES_ROOT = TEMPLATE_ROOT / "templates"
LOGS_DIR = TEMPLATE_ROOT / "logs"
RENDER_LOG_PATH = LOGS_DIR / "renders.csv"

SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
EPISODE_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


class TemplateError(RuntimeError):
    """A user-facing configuration or workflow error."""


def validate_slug(value: str, kind: str = "name") -> str:
    slug = value.strip().lower()
    if not SLUG_RE.match(slug):
        raise TemplateError(
            f"Invalid {kind} '{value}'. Use lowercase letters, numbers and hyphens only."
        )
    return slug


def series_dir(series: str) -> Path:
    slug = validate_slug(series, "series name")
    path = SERIES_ROOT / slug
    if not path.is_dir():
        raise TemplateError(
            f"Series '{slug}' was not found at {path}. Run: new-series {slug}"
        )
    return path


def episode_dir(series: str, episode: str, must_exist: bool = False) -> Path:
    ep = validate_slug(episode, "episode name")
    path = series_dir(series) / "episodes" / ep
    if must_exist and not path.is_dir():
        raise TemplateError(
            f"Episode '{ep}' was not found for series '{series}'. Run: new-episode {series} {ep}"
        )
    return path


def raw_dir(series: str) -> Path:
    return series_dir(series) / "raw"


def raw_script_path(series: str, episode: str) -> Path:
    ep = validate_slug(episode, "episode name")
    return raw_dir(series) / f"{ep}.txt"


def raw_voiceover_path(series: str, episode: str) -> Path:
    ep = validate_slug(episode, "episode name")
    return raw_dir(series) / f"{ep}.mp3"


def storyboard_path(series: str, episode: str) -> Path:
    return episode_dir(series, episode) / "storyboard.json"


def draft_storyboard_path(series: str, episode: str) -> Path:
    return episode_dir(series, episode) / "storyboard.draft.json"


def generated_dir(series: str, episode: str) -> Path:
    path = episode_dir(series, episode) / "generated"
    path.mkdir(parents=True, exist_ok=True)
    return path


def load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise TemplateError(f"Required file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise TemplateError(f"Invalid JSON in {path}: {exc}") from exc


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def next_output_path(directory: Path) -> Path:
    """Return output.mp4, output-v2.mp4, output-v3.mp4, ... without overwriting."""
    directory.mkdir(parents=True, exist_ok=True)
    candidate = directory / "output.mp4"
    if not candidate.exists():
        return candidate
    index = 2
    while True:
        candidate = directory / f"output-v{index}.mp4"
        if not candidate.exists():
            return candidate
        index += 1


def output_version_name(path: Path) -> str:
    stem = path.stem
    return "output" if stem == "output" else stem
