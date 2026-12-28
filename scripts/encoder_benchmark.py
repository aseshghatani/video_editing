from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path


TEMPLATE_ROOT = Path(__file__).resolve().parents[1]
if str(TEMPLATE_ROOT) not in sys.path:
    sys.path.insert(0, str(TEMPLATE_ROOT))

from src.config import load_style  # noqa: E402
from src.paths import load_json, series_dir, write_json  # noqa: E402
from src.render_core import FrameRenderer  # noqa: E402


SETTINGS = [
    {
        "name": "nvenc_p5_cq19",
        "codec": "h264_nvenc",
        "args": ["-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "19", "-b:v", "0"],
    },
    {
        "name": "nvenc_p4_cq18",
        "codec": "h264_nvenc",
        "args": ["-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq", "-rc", "vbr", "-cq", "18", "-b:v", "0"],
    },
    {
        "name": "libx264_medium_crf18",
        "codec": "libx264",
        "args": ["-c:v", "libx264", "-preset", "medium", "-crf", "18"],
    },
]


def _run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def _render_reference(series: str, episode: str, spans: list[tuple[float, int]]) -> tuple[Path, int, int, int]:
    style = load_style(series)
    storyboard = load_json(series_dir(series) / "episodes" / episode / "storyboard.json")
    width = int(style["resolution"]["width"])
    height = int(style["resolution"]["height"])
    fps = int(style["resolution"]["fps"])
    gen = series_dir(series) / "episodes" / episode / "generated"
    work = TEMPLATE_ROOT / ".tmp" / "nvenc_bench"
    work.mkdir(parents=True, exist_ok=True)
    raw_path = work / "reference.rgb"
    renderer = FrameRenderer(
        series_root=series_dir(series),
        storyboard=storyboard,
        style=style,
        layer_cache_dir=gen / "render_cache" / "layers",
    )
    total = sum(count for _, count in spans)
    t0 = time.perf_counter()
    with raw_path.open("wb") as handle:
        for start_t, count in spans:
            for idx in range(count):
                t = start_t + idx / fps
                fi = int(round(t * fps))
                handle.write(renderer.render(t, fi).tobytes())
    render_s = time.perf_counter() - t0
    print(f"rendered {total} frames in {render_s:.2f}s ({total / render_s:.2f} fps)", flush=True)
    return raw_path, total, width, height


def _encode(raw_path: Path, frames: int, width: int, height: int, fps: int, spec: dict, out_path: Path) -> dict:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", str(raw_path),
        "-an", *spec["args"], "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path),
    ]
    t0 = time.perf_counter()
    proc = _run(cmd)
    encode_s = time.perf_counter() - t0
    if proc.returncode != 0:
        return {"name": spec["name"], "ok": False, "error": proc.stderr[-500:], "encode_s": round(encode_s, 3)}
    decode = _run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(out_path), "-f", "null", "-"])
    ssim_proc = _run([
        "ffmpeg", "-hide_banner", "-i", str(out_path),
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", str(raw_path),
        "-lavfi", "[0:v]format=yuv420p[a];[1:v]format=yuv420p[b];[a][b]ssim",
        "-an", "-f", "null", "-",
    ])
    match = re.search(r"SSIM.*?All:\s*([0-9.]+)", ssim_proc.stderr)
    ssim_all = float(match.group(1)) if match else None
    size = out_path.stat().st_size
    duration = frames / fps
    return {
        "name": spec["name"],
        "codec": spec["codec"],
        "ok": True,
        "encode_s": round(encode_s, 3),
        "encode_fps": round(frames / encode_s, 2) if encode_s > 0 else None,
        "file_size_bytes": size,
        "bitrate_kbps": round(size * 8 / 1000 / duration, 1),
        "decode_ok": decode.returncode == 0,
        "ssim_all": ssim_all,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--series", default="dhundh-ki-pukaar")
    parser.add_argument("--episode", default="ep01")
    parser.add_argument("--spans", default="0.8:30,21.8:30,32.6:30")
    parser.add_argument("--out-json", default="logs/encoder_benchmark.json")
    args = parser.parse_args()
    spans = [(float(part.split(":")[0]), int(part.split(":")[1])) for part in args.spans.split(",")]
    raw_path, frames, width, height = _render_reference(args.series, args.episode, spans)
    work = raw_path.parent
    results = []
    for spec in SETTINGS:
        out_path = work / f"{spec['name']}.mp4"
        result = _encode(raw_path, frames, width, height, 30, spec, out_path)
        print(json.dumps(result), flush=True)
        results.append(result)
    payload = {
        "series": args.series,
        "episode": args.episode,
        "frames": frames,
        "resolution": f"{width}x{height}",
        "fps": 30,
        "spans": spans,
        "results": results,
    }
    out_json = TEMPLATE_ROOT / args.out_json
    write_json(out_json, payload)
    print(f"wrote {out_json}", flush=True)
    raw_path.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
