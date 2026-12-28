from __future__ import annotations

import concurrent.futures
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import load_style, verify_character_assets
from .paths import (
    RENDER_LOG_PATH,
    TemplateError,
    episode_dir,
    generated_dir,
    load_json,
    next_output_path,
    output_version_name,
    series_dir,
    write_json,
)
from .render_core import FrameRenderer, build_audio_mix, run
from .render_log import RenderLog


def _sha256_bytes(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def _probe_video(path: Path) -> dict[str, Any]:
    proc = run([
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size,bit_rate:stream=codec_name,width,height,r_frame_rate,nb_frames,pix_fmt,sample_rate,channels,duration",
        "-of", "json", str(path),
    ])
    if proc.returncode != 0:
        raise TemplateError(f"ffprobe failed for {path}: {proc.stderr[-500:]}")
    return json.loads(proc.stdout)


def _nvenc_works(width: int, height: int, fps: int, work_dir: Path) -> bool:
    probe = work_dir / "nvenc_probe.mp4"
    proc = run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"color=c=black:s={width}x{height}:r={fps}:d=0.2",
        "-c:v", "h264_nvenc", "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "19", "-b:v", "0",
        "-pix_fmt", "yuv420p", str(probe),
    ])
    ok = proc.returncode == 0 and probe.exists() and probe.stat().st_size > 0
    probe.unlink(missing_ok=True)
    return ok


def _encoder_args(style: dict[str, Any], use_gpu: bool, threads: int | None = None) -> list[str]:
    enc = style.get("render", {}).get("encoder", {})
    if use_gpu:
        gpu = enc.get("gpu", {})
        args = ["-c:v", "h264_nvenc", "-preset", str(gpu.get("preset", "p5"))]
        if gpu.get("tune"):
            args += ["-tune", str(gpu["tune"])]
        if gpu.get("rc"):
            args += ["-rc", str(gpu["rc"])]
        args += ["-cq", str(gpu.get("cq", 19)), "-b:v", "0"]
    else:
        cpu = enc.get("cpu", {})
        args = ["-c:v", "libx264", "-preset", str(cpu.get("preset", "medium")), "-crf", str(cpu.get("crf", 18))]
        if threads:
            args += ["-threads", str(int(threads))]
    args += ["-pix_fmt", str(enc.get("pix_fmt", "yuv420p"))]
    return args


def _worker_render_segment(task: dict[str, Any]) -> dict[str, Any]:
    """Render one shot to an encoded MP4 segment (resumable and compact)."""
    series_root = Path(task["series_root"])
    storyboard = task["storyboard"]
    style = task["style"]
    out_seg = Path(task["out_seg"])
    out_meta = Path(task["out_meta"])
    width = int(task["width"])
    height = int(task["height"])
    fps = int(task["fps"])
    frames = int(task["frames"])
    first_frame = int(task["first_frame"])
    renderer = FrameRenderer(
        series_root=series_root,
        storyboard=storyboard,
        style=style,
        layer_cache_dir=Path(task["layer_cache_dir"]) if task.get("layer_cache_dir") else None,
    )
    t0 = time.perf_counter()
    out_seg.parent.mkdir(parents=True, exist_ok=True)
    tmp_seg = out_seg.with_name(out_seg.stem + ".tmp.mp4")
    tmp_seg.unlink(missing_ok=True)
    threads = task.get("threads")
    enc_cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps), "-i", "-",
        "-an", *_encoder_args(style, bool(task.get("use_gpu")), threads),
        "-movflags", "+faststart", str(tmp_seg),
    ]
    proc = subprocess.Popen(enc_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    assert proc.stdin is not None and proc.stderr is not None
    render_sum = 0.0
    pipe_sum = 0.0
    try:
        for local in range(frames):
            fi = first_frame + local
            t = fi / fps
            tr = time.perf_counter()
            frame = renderer.render(t, fi)
            render_sum += time.perf_counter() - tr
            tw = time.perf_counter()
            proc.stdin.write(frame.tobytes())
            pipe_sum += time.perf_counter() - tw
        proc.stdin.close()
        stderr = proc.stderr.read().decode("utf-8", errors="replace")
        ret = proc.wait()
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
        tmp_seg.unlink(missing_ok=True)
        raise
    if ret != 0:
        tmp_seg.unlink(missing_ok=True)
        raise TemplateError(f"segment encode failed for {task['shot_id']} ({ret}): {stderr[-600:]}")
    tmp_seg.replace(out_seg)
    meta = {
        "task_id": task["task_id"],
        "shot": task["shot_id"],
        "chunk": task["chunk_index"],
        "first_frame": first_frame,
        "frames": frames,
        "draw_s": round(render_sum, 4),
        "inline_encode_s": round(pipe_sum, 4),
        "total_s": round(time.perf_counter() - t0, 4),
        "file": out_seg.name,
        "bytes": out_seg.stat().st_size,
    }
    out_meta.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta


def _spawn_worker(task: dict[str, Any], io_dir: Path) -> dict[str, Any]:
    """Run one render task in an isolated subprocess (sandbox-safe process parallelism)."""
    io_dir.mkdir(parents=True, exist_ok=True)
    task_id = str(task.get("task_id") or task.get("name") or "task")
    task_path = io_dir / f"{task_id}.task.json"
    result_path = io_dir / f"{task_id}.result.json"
    result_path.unlink(missing_ok=True)
    payload = {**task, "result_json": str(result_path)}
    task_path.write_text(json.dumps(payload), encoding="utf-8")
    template_root = Path(__file__).resolve().parents[1]
    proc = subprocess.run(
        [sys.executable, "-m", "src.render_worker", "--task-json", str(task_path)],
        cwd=str(template_root),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    task_path.unlink(missing_ok=True)
    result: dict[str, Any] = {}
    if result_path.exists():
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except Exception as exc:
            result = {"ok": False, "error": f"Unreadable worker result: {exc}"}
        result_path.unlink(missing_ok=True)
    if proc.returncode != 0 or not result.get("ok"):
        detail = str(result.get("error") or result.get("traceback") or proc.stderr or proc.stdout or "worker failed")
        raise TemplateError(detail.strip()[-900:])
    return result


def _shot_chunks(storyboard: dict[str, Any], fps: int, total_frames: int) -> list[dict[str, Any]]:
    chunks: list[dict[str, Any]] = []
    shots = storyboard.get("shots", [])
    for shot_index, shot in enumerate(shots):
        start_frame = int(round(float(shot.get("start", 0.0)) * fps))
        end_frame = total_frames if shot_index == len(shots) - 1 else int(round(float(shot.get("end", 0.0)) * fps))
        end_frame = min(total_frames, max(start_frame, end_frame))
        count = end_frame - start_frame
        if count <= 0:
            continue
        chunks.append({
            "shot_id": str(shot.get("id", f"S{shot_index + 1:02d}")),
            "shot_index": shot_index,
            "start_frame": start_frame,
            "end_frame": end_frame,
            "frames": count,
        })
    return chunks


def _load_cached_segment(task: dict[str, Any]) -> dict[str, Any] | None:
    out_seg = Path(task["out_seg"])
    out_meta = Path(task["out_meta"])
    if not (out_seg.exists() and out_meta.exists()):
        return None
    try:
        meta = json.loads(out_meta.read_text(encoding="utf-8"))
        if meta.get("frames") != task["frames"] or meta.get("first_frame") != task["first_frame"]:
            return None
        if meta.get("file") != out_seg.name:
            return None
        if int(meta.get("bytes", -1)) != out_seg.stat().st_size:
            return None
        if int(meta.get("bytes", 0)) <= 0:
            return None
        return meta
    except Exception:
        return None


def _code_fingerprint() -> str:
    import hashlib
    digest = hashlib.sha256()
    src_root = Path(__file__).resolve().parent
    files = [src_root / "render_core.py", *sorted((src_root / "components").glob("*.py"))]
    for path in files:
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()[:12]


def _build_contact_sheet(
    *,
    frames: list[Image.Image],
    times: list[float],
    columns: int,
    thumb_width: int,
    thumb_height: int,
    destination: Path,
    label_font_path: Path,
) -> None:
    rows = math.ceil(len(frames) / columns) if frames else 1
    sheet = Image.new("RGB", (columns * thumb_width, rows * thumb_height), (12, 12, 14))
    try:
        label_font = ImageFont.truetype(str(label_font_path), max(14, thumb_height // 15))
    except Exception:
        label_font = ImageFont.load_default()
    for idx, (frame, t) in enumerate(zip(frames, times)):
        thumb = frame.resize((thumb_width, thumb_height), Image.Resampling.LANCZOS)
        draw = ImageDraw.Draw(thumb)
        label = f"{t:05.2f}s"
        box = draw.textbbox((0, 0), label, font=label_font)
        draw.rectangle([0, 0, box[2] - box[0] + 16, box[3] - box[1] + 12], fill=(0, 0, 0))
        draw.text((8, 5), label, font=label_font, fill=(255, 255, 255))
        sheet.paste(thumb, ((idx % columns) * thumb_width, (idx // columns) * thumb_height))
    destination.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(destination, quality=92)


def _qa_export(
    *,
    output_path: Path,
    storyboard: dict[str, Any],
    style: dict[str, Any],
    qa_dir: Path,
    contact_sheet_path: Path,
) -> dict[str, Any]:
    qa_dir.mkdir(parents=True, exist_ok=True)
    probe = _probe_video(output_path)
    streams = probe.get("streams", [])
    video = next((s for s in streams if s.get("codec_name")), {})
    audio = next((s for s in streams if s.get("codec_name") == "aac"), {})
    dec = run(["ffmpeg", "-hide_banner", "-v", "error", "-i", str(output_path), "-f", "null", "-"])
    duration = float(probe.get("format", {}).get("duration", 0.0))
    expected_duration = float(storyboard.get("timing", {}).get("duration_s", 0.0))
    expected_frames = int(round(expected_duration * int(style["resolution"]["fps"])))
    width = int(video.get("width", 0))
    height = int(video.get("height", 0))
    video_duration = float(video.get("duration", duration))
    audio_duration = float(audio.get("duration", 0.0))
    expected_w = int(style["resolution"]["width"])
    expected_h = int(style["resolution"]["height"])
    checks = {
        "decode_ok": dec.returncode == 0,
        "resolution_ok": width == expected_w and height == expected_h,
        "fps_ok": str(video.get("r_frame_rate", "")) == "30/1",
        "duration_ok": abs(duration - expected_duration) <= 0.08,
        "frames_ok": int(video.get("nb_frames", -1)) == expected_frames,
        "video_duration_ok": abs(video_duration - expected_duration) <= 0.08,
        "audio_duration_ok": abs(audio_duration - expected_duration) <= 0.08,
        "audio_sample_rate_ok": str(audio.get("sample_rate", "")) == str(style.get("audio", {}).get("sample_rate", 48000)),
        "audio_stream_ok": bool(audio),
        "contact_sheet_ok": contact_sheet_path.exists() and contact_sheet_path.stat().st_size > 0,
        "size_ok": output_path.stat().st_size > 100_000,
    }
    result = {
        "output": str(output_path),
        "probe": probe,
        "checks": checks,
        "passed": all(checks.values()),
        "decode_stderr": dec.stderr.strip()[-500:],
    }
    (qa_dir / "qa_export.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _write_qa_markdown(path: Path, result: dict[str, Any], log_row: dict[str, Any] | None) -> None:
    lines = ["# QA Report", ""]
    lines.append(f"- Output: `{result['output']}`")
    lines.append(f"- Passed: **{result['passed']}**")
    for key, value in result.get("checks", {}).items():
        lines.append(f"- {key}: **{value}**")
    if log_row:
        lines.append("")
        lines.append("## Render timing")
        for key in ["audio_s", "captions_s", "drawing_s", "encoding_s", "total_s", "file_size_bytes", "encoder", "workers"]:
            lines.append(f"- {key}: `{log_row.get(key)}`")
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def run_pipeline(
    *,
    series: str,
    episode: str,
    storyboard: dict[str, Any],
    style: dict[str, Any],
    preview: bool,
    script_path: Path,
    vo_path: Path,
) -> dict[str, Any]:
    started = time.perf_counter()
    series_root = series_dir(series)
    ep_dir = episode_dir(series, episode, must_exist=True)
    gen_dir = generated_dir(series, episode)
    qa_dir = gen_dir / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    logs_dir = RENDER_LOG_PATH.parent
    logs_dir.mkdir(parents=True, exist_ok=True)

    asset_problems = verify_character_assets(series)
    if asset_problems:
        raise TemplateError("Character reference verification failed: " + "; ".join(asset_problems))

    fps = int(style["resolution"].get("fps", 30))
    width = int(style["resolution"]["width"])
    height = int(style["resolution"]["height"])
    duration_s = float(storyboard.get("timing", {}).get("duration_s", 0.0))
    total_frames = int(round(duration_s * fps))
    if total_frames <= 0:
        raise TemplateError("Storyboard duration must produce at least one frame.")

    render_cfg = style.get("render", {})
    workers_cfg = render_cfg.get("workers", "auto")
    max_workers = int(render_cfg.get("max_workers", 4))
    workers = max(1, min(max_workers, os.cpu_count() or 1)) if workers_cfg == "auto" else max(1, min(max_workers, int(workers_cfg)))

    encoder_cfg = render_cfg.get("encoder", {})
    prefer = str(encoder_cfg.get("prefer", "auto"))
    use_gpu = False
    if prefer in {"auto", "gpu"}:
        use_gpu = _nvenc_works(width, height, fps, qa_dir)
        if prefer == "gpu" and not use_gpu:
            raise TemplateError("GPU encoding was requested but h264_nvenc probe failed.")
    encoder_name = "h264_nvenc" if use_gpu else "libx264"

    render_log = RenderLog(RENDER_LOG_PATH)
    settings = {
        "resolution": f"{width}x{height}",
        "fps": fps,
        "workers": workers,
        "encoder": encoder_name,
        "preview": bool(preview),
        "cache_layers": bool(render_cfg.get("cache_layers", True)),
        "backend": storyboard.get("timing", {}).get("mode"),
    }

    try:
        # 1. Audio
        t_audio = time.perf_counter()
        audio_info = build_audio_mix(
            vo_path=vo_path,
            storyboard=storyboard,
            style=style,
            output_dir=gen_dir / "audio",
        )
        audio_s = time.perf_counter() - t_audio

        # 2. Captions / overlay prep timing
        t_captions = time.perf_counter()
        cache_layers = bool(render_cfg.get("cache_layers", True))
        layer_cache_dir = gen_dir / "render_cache" / "layers" if cache_layers else None
        renderer = FrameRenderer(
            series_root=series_root,
            storyboard=storyboard,
            style=style,
            layer_cache_dir=layer_cache_dir,
        )
        caption_event_count = len(renderer.caption_events)
        captions_s = time.perf_counter() - t_captions

        if preview:
            sample_times = [
                round(float(shot.get("start", 0.0)) + min(0.55, 0.45 * max(0.0, float(shot.get("end", 0.0)) - float(shot.get("start", 0.0)))), 3)
                for shot in storyboard.get("shots", [])
            ]
            if not sample_times:
                sample_times = [duration_s * 0.5]
            sample_dir = qa_dir / "preview_frames"
            sample_dir.mkdir(parents=True, exist_ok=True)
            frames: list[Image.Image] = []
            t_draw = time.perf_counter()
            for idx, t in enumerate(sample_times):
                fi = int(round(t * fps))
                frame = renderer.render(t, fi)
                frame.save(sample_dir / f"preview_{idx + 1:02d}_{t:05.2f}s.jpg", quality=92)
                frames.append(frame)
            drawing_s = time.perf_counter() - t_draw
            preview_cfg = render_cfg.get("preview", {})
            sheet_path = qa_dir / "contact_sheet.jpg"
            _build_contact_sheet(
                frames=frames,
                times=sample_times,
                columns=int(preview_cfg.get("sheet_columns", 4)),
                thumb_width=int(preview_cfg.get("thumb_width", 480)),
                thumb_height=int(preview_cfg.get("thumb_height", 270)),
                destination=sheet_path,
                label_font_path=series_root / "fonts" / "Lato-Bold.ttf",
            )
            total_s = time.perf_counter() - started
            log_row = render_log.append(
                series=series, episode=episode, version="preview", settings=settings,
                video_length_s=duration_s, fps=fps, workers=workers, encoder=encoder_name,
                audio_s=audio_s, captions_s=captions_s, drawing_s=drawing_s, encoding_s=0.0,
                total_s=total_s, file_size_bytes=sheet_path.stat().st_size, status="preview",
            )
            result = {
                "status": "preview",
                "contact_sheet": str(sheet_path),
                "samples": [str(p) for p in sorted(sample_dir.glob("preview_*.jpg"))],
                "caption_events": caption_event_count,
                "timings": {"audio_s": round(audio_s, 3), "captions_s": round(captions_s, 3),
                            "drawing_s": round(drawing_s, 3), "total_s": round(total_s, 3)},
            }
            write_json(qa_dir / "preview_result.json", result)
            return result

        # 3. Render shots to encoded segments in parallel with resume + layer cache.
        cache_root = gen_dir / "render_cache"
        seg_dir = cache_root / "segments"
        seg_dir.mkdir(parents=True, exist_ok=True)
        cache_version = int(render_cfg.get("layer_cache_version", 1))
        cache_sig = _sha256_bytes(json.dumps({
            "storyboard": storyboard,
            "style": style,
            "encoder": encoder_name,
            "version": cache_version,
            "code": _code_fingerprint(),
        }, sort_keys=True).encode("utf-8"))[:16]
        for stale in seg_dir.iterdir():
            if stale.is_file() and not stale.name.startswith(cache_sig + "_"):
                stale.unlink(missing_ok=True)
        chunks = _shot_chunks(storyboard, fps, total_frames)
        tasks: list[dict[str, Any]] = []
        cpu_threads = max(1, (os.cpu_count() or 1) // max(1, workers))
        for chunk in chunks:
            task_id = f"{cache_sig}_{chunk['shot_id']}_{chunk['start_frame']:05d}_{chunk['end_frame']:05d}"
            seg_path = seg_dir / f"{task_id}.mp4"
            meta_path = seg_dir / f"{task_id}.json"
            tasks.append({
                **chunk,
                "chunk_index": 0,
                "task_id": task_id,
                "series_root": str(series_root),
                "storyboard": storyboard,
                "style": style,
                "width": width,
                "height": height,
                "fps": fps,
                "first_frame": chunk["start_frame"],
                "out_seg": str(seg_path),
                "out_meta": str(meta_path),
                "layer_cache_dir": str(layer_cache_dir) if layer_cache_dir else None,
                "use_gpu": use_gpu,
                "threads": None if use_gpu else cpu_threads,
                "cache_version": cache_version,
            })
        t_draw = time.perf_counter()
        metas: list[dict[str, Any]] = []
        to_render: list[dict[str, Any]] = []
        cached_count = 0
        for task in tasks:
            cached = _load_cached_segment(task)
            if cached is not None:
                cached["cached"] = True
                cached_count += 1
                metas.append(cached)
            else:
                to_render.append(task)
        if to_render:
            io_dir = cache_root / "worker_io"
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(_spawn_worker, task, io_dir) for task in to_render]
                for fut in concurrent.futures.as_completed(futures):
                    meta = dict(fut.result()["meta"])
                    meta["cached"] = False
                    metas.append(meta)
        metas.sort(key=lambda m: int(m["first_frame"]))
        drawing_s = time.perf_counter() - t_draw
        aggregate_draw_s = round(sum(float(m.get("draw_s", 0.0)) for m in metas), 3)
        aggregate_inline_encode_s = round(sum(float(m.get("inline_encode_s", 0.0)) for m in metas), 3)

        # 4. Concatenate encoded segments (stream copy) and mux the audio master.
        t_enc = time.perf_counter()
        out_path = next_output_path(gen_dir)
        version = output_version_name(out_path)
        tmp_out = gen_dir / f".{out_path.stem}.tmp.mp4"
        tmp_out.unlink(missing_ok=True)
        concat_list = cache_root / f"{cache_sig}_concat.txt"
        concat_lines: list[str] = []
        for meta in metas:
            seg_path = seg_dir / str(meta["file"])
            if not seg_path.exists():
                raise TemplateError(f"Cached segment missing: {seg_path}")
            safe_path = str(seg_path.resolve()).replace("\\", "/").replace("'", "'\\''")
            concat_lines.append(f"file '{safe_path}'")
        concat_list.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
        enc_cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(concat_list),
            "-i", str(audio_info["audio_path"]),
            "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
            "-c:a", "aac", "-b:a", str(style.get("audio", {}).get("encoder", {}).get("audio_bitrate", "192k")),
            "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(tmp_out),
        ]
        mux = run(enc_cmd)
        if mux.returncode != 0:
            tmp_out.unlink(missing_ok=True)
            raise TemplateError(f"ffmpeg concat/mux failed ({mux.returncode}): {mux.stderr[-700:]}")
        tmp_out.replace(out_path)
        encoding_s = time.perf_counter() - t_enc

        # 5. Contact sheet from final render.
        sheet_cfg = render_cfg.get("contact_sheet", {})
        frame_count_sheet = int(sheet_cfg.get("frames", 16))
        sheet_times = [
            round((idx + 0.5) * duration_s / max(1, frame_count_sheet), 3)
            for idx in range(frame_count_sheet)
        ]
        sheet_frames: list[Image.Image | None] = [None] * len(sheet_times)
        if sheet_times:
            sheet_raw_dir = qa_dir / "_sheet_frames"
            sheet_raw_dir.mkdir(parents=True, exist_ok=True)
            sheet_workers = max(1, min(workers, len(sheet_times)))
            groups: list[list[dict[str, Any]]] = [[] for _ in range(sheet_workers)]
            for idx, t in enumerate(sheet_times):
                groups[idx % sheet_workers].append({
                    "index": idx,
                    "t": t,
                    "out_png": str(sheet_raw_dir / f"frame_{idx:02d}.jpg"),
                })
            sheet_tasks = [
                {
                    "mode": "frames",
                    "task_id": f"sheet_group_{group_idx:02d}",
                    "name": f"sheet_group_{group_idx:02d}",
                    "items": items,
                    "fps": fps,
                    "series_root": str(series_root),
                    "storyboard": storyboard,
                    "style": style,
                    "layer_cache_dir": str(layer_cache_dir) if layer_cache_dir else None,
                }
                for group_idx, items in enumerate(groups)
                if items
            ]
            io_dir = cache_root / "worker_io"
            with concurrent.futures.ThreadPoolExecutor(max_workers=sheet_workers) as pool:
                futures = [pool.submit(_spawn_worker, task, io_dir) for task in sheet_tasks]
                for fut in concurrent.futures.as_completed(futures):
                    res = fut.result()
                    for item in res.get("outputs", []):
                        idx = int(item["index"])
                        with Image.open(item["out_png"]) as handle:
                            sheet_frames[idx] = handle.convert("RGB").copy()
            for stale_frame in sheet_raw_dir.glob("frame_*.jpg"):
                stale_frame.unlink(missing_ok=True)
            try:
                sheet_raw_dir.rmdir()
            except OSError:
                pass
        ordered_frames = [frame for frame in sheet_frames if frame is not None]
        contact_sheet_path = qa_dir / "contact_sheet.jpg"
        _build_contact_sheet(
            frames=ordered_frames,
            times=sheet_times,
            columns=int(sheet_cfg.get("columns", 4)),
            thumb_width=int(sheet_cfg.get("thumb_width", 480)),
            thumb_height=int(sheet_cfg.get("thumb_height", 270)),
            destination=contact_sheet_path,
            label_font_path=series_root / "fonts" / "Lato-Bold.ttf",
        )

        # 6. QA export checks.
        qa_result = _qa_export(
            output_path=out_path,
            storyboard=storyboard,
            style=style,
            qa_dir=qa_dir,
            contact_sheet_path=contact_sheet_path,
        )
        if not qa_result["passed"]:
            raise TemplateError("Export QA failed: " + json.dumps(qa_result["checks"]))

        total_s = time.perf_counter() - started
        log_row = render_log.append(
            series=series, episode=episode, version=version, settings=settings,
            video_length_s=duration_s, fps=fps, workers=workers, encoder=encoder_name,
            audio_s=audio_s, captions_s=captions_s, drawing_s=drawing_s, encoding_s=encoding_s,
            total_s=total_s, file_size_bytes=out_path.stat().st_size, status="success",
        )
        _write_qa_markdown(qa_dir / "qa_report.md", qa_result, log_row)
        result = {
            "status": "success",
            "output": str(out_path),
            "contact_sheet": str(contact_sheet_path),
            "version": version,
            "sha256": __import__("hashlib").sha256(out_path.read_bytes()).hexdigest().upper(),
            "workers": workers,
            "encoder": encoder_name,
            "cached_chunks": cached_count,
            "rendered_chunks": len(to_render),
            "cache_signature": cache_sig,
            "timings": {
                "audio_s": round(audio_s, 3),
                "captions_s": round(captions_s, 3),
                "drawing_s": round(drawing_s, 3),
                "encoding_s": round(encoding_s, 3),
                "total_s": round(total_s, 3),
                "aggregate_draw_s": aggregate_draw_s,
                "aggregate_inline_encode_s": aggregate_inline_encode_s,
            },
        }
        write_json(qa_dir / "render_result.json", result)
        return result
    except Exception as exc:
        total_s = time.perf_counter() - started
        try:
            render_log.append(
                series=series, episode=episode, version="output", settings=settings,
                video_length_s=duration_s, fps=fps, workers=workers, encoder=encoder_name,
                total_s=total_s, status="failed", error=str(exc),
            )
        except Exception:
            pass
        raise
