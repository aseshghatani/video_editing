from __future__ import annotations

import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any

from PIL import Image


def _execute(task: dict[str, Any]) -> dict[str, Any]:
    from . import pipeline
    from .render_core import FrameRenderer

    mode = task.get("mode", "segment")
    if mode == "segment":
        meta = pipeline._worker_render_segment(task)
        return {"ok": True, "mode": "segment", "meta": meta}
    if mode == "frame":
        renderer = FrameRenderer(
            series_root=Path(task["series_root"]),
            storyboard=task["storyboard"],
            style=task["style"],
            layer_cache_dir=Path(task["layer_cache_dir"]) if task.get("layer_cache_dir") else None,
        )
        t = float(task["t"])
        fi = int(round(t * int(task["fps"])))
        frame = renderer.render(t, fi)
        out_png = Path(task["out_png"])
        out_png.parent.mkdir(parents=True, exist_ok=True)
        frame.save(out_png, quality=92)
        return {"ok": True, "mode": "frame", "index": int(task["index"]), "out_png": str(out_png)}
    if mode == "frames":
        renderer = FrameRenderer(
            series_root=Path(task["series_root"]),
            storyboard=task["storyboard"],
            style=task["style"],
            layer_cache_dir=Path(task["layer_cache_dir"]) if task.get("layer_cache_dir") else None,
        )
        fps = int(task["fps"])
        outputs: list[dict[str, Any]] = []
        for item in task["items"]:
            t = float(item["t"])
            fi = int(round(t * fps))
            frame = renderer.render(t, fi)
            out_png = Path(item["out_png"])
            out_png.parent.mkdir(parents=True, exist_ok=True)
            frame.save(out_png, quality=92)
            outputs.append({"index": int(item["index"]), "out_png": str(out_png)})
        return {"ok": True, "mode": "frames", "outputs": outputs}
    raise ValueError(f"Unknown worker mode: {mode}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-json", required=True)
    args = parser.parse_args(argv)
    task_path = Path(args.task_json)
    result_path = task_path.with_suffix(".result.json")
    try:
        task = json.loads(task_path.read_text(encoding="utf-8"))
        result_path = Path(task.get("result_json", result_path))
        result = _execute(task)
        rc = 0
    except Exception as exc:
        result = {
            "ok": False,
            "error": f"{type(exc).__name__}: {exc}",
            "traceback": traceback.format_exc(),
        }
        rc = 1
    result_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = result_path.with_suffix(result_path.suffix + ".tmp")
    tmp.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    tmp.replace(result_path)
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
