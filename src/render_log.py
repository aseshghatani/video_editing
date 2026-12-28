from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


COLUMNS = [
    "timestamp",
    "series",
    "episode",
    "version",
    "settings_json",
    "video_length_s",
    "fps",
    "workers",
    "encoder",
    "audio_s",
    "captions_s",
    "drawing_s",
    "encoding_s",
    "total_s",
    "file_size_bytes",
    "status",
    "error",
]


def _pack_settings(settings: dict[str, Any] | None) -> str:
    return json.dumps(settings or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


class RenderLog:
    """Append-only CSV log for every render attempt."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_header()

    def _ensure_header(self) -> None:
        if self.path.exists() and self.path.stat().st_size > 0:
            with self.path.open("r", encoding="utf-8", newline="") as handle:
                header = next(csv.reader(handle), [])
            if header != COLUMNS:
                raise ValueError(
                    f"Unexpected header in {self.path}. Expected {COLUMNS}, got {header}."
                )
            return
        with self.path.open("w", encoding="utf-8", newline="") as handle:
            csv.DictWriter(handle, fieldnames=COLUMNS).writeheader()

    def append(
        self,
        *,
        series: str,
        episode: str,
        version: str = "output",
        settings: dict[str, Any] | None = None,
        video_length_s: float = 0.0,
        fps: int = 30,
        workers: int = 1,
        encoder: str = "",
        audio_s: float = 0.0,
        captions_s: float = 0.0,
        drawing_s: float = 0.0,
        encoding_s: float = 0.0,
        total_s: float = 0.0,
        file_size_bytes: int = 0,
        status: str = "success",
        error: str = "",
    ) -> dict[str, Any]:
        if status not in {"success", "failed", "preview", "cancelled"}:
            raise ValueError(f"Unsupported render status: {status}")
        row = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "series": series,
            "episode": episode,
            "version": version,
            "settings_json": _pack_settings(settings),
            "video_length_s": f"{video_length_s:.3f}",
            "fps": int(fps),
            "workers": int(workers),
            "encoder": encoder,
            "audio_s": f"{audio_s:.3f}",
            "captions_s": f"{captions_s:.3f}",
            "drawing_s": f"{drawing_s:.3f}",
            "encoding_s": f"{encoding_s:.3f}",
            "total_s": f"{total_s:.3f}",
            "file_size_bytes": int(file_size_bytes),
            "status": status,
            "error": " ".join(str(error).split()),
        }
        with self.path.open("a", encoding="utf-8", newline="") as handle:
            csv.DictWriter(handle, fieldnames=COLUMNS).writerow(row)
        return row
