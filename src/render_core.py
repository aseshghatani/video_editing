from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw
from scipy.io import wavfile
from scipy.ndimage import gaussian_filter1d
from scipy.signal import butter, sosfilt

from .components.common import FontBook, canvas_size, clamp, ease, lerp, palette, rgba
from .components.overlays import build_caption_events, draw_caption_event, draw_overlay
from .components.scenes import build_static_background, render_scene
from .paths import TemplateError


def run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs)


def _smoothstep(value: np.ndarray | float) -> np.ndarray | float:
    clipped = np.clip(value, 0.0, 1.0)
    return clipped * clipped * (3.0 - 2.0 * clipped)


def _smooth_mask(mask: np.ndarray, sigma_s: float, sr: int) -> np.ndarray:
    """Fast Gaussian smoothing for long per-sample masks (O(n) instead of O(n*sigma))."""
    if len(mask) == 0 or sigma_s <= 0:
        return mask
    step = max(1, sr // 1000)
    if step > 1 and len(mask) > step * 4:
        coarse = mask[::step]
        coarse_sigma = sigma_s * (sr / step)
        smoothed = gaussian_filter1d(coarse, coarse_sigma, mode="nearest")
        positions = np.arange(len(mask), dtype=np.float64) / step
        return np.interp(positions, np.arange(len(smoothed), dtype=np.float64), smoothed)
    return gaussian_filter1d(mask, sigma_s * sr, mode="nearest")


def add_whistle(buf_l: np.ndarray, buf_r: np.ndarray, start_s: float, dur_s: float,
                gain: float, rng: np.random.Generator, sr: int) -> None:
    i0 = int(start_s * sr)
    if i0 >= len(buf_l):
        return
    count = min(int(dur_s * sr), len(buf_l) - i0)
    wt = np.linspace(0.0, dur_s, count, endpoint=False)
    env = np.sin(np.pi * np.clip(wt / dur_s, 0.0, 1.0)) ** 1.7
    sig = (
        0.55 * np.sin(2 * np.pi * 392.0 * wt)
        + 0.35 * np.sin(2 * np.pi * 466.16 * wt)
        + 0.22 * np.sin(2 * np.pi * 587.33 * wt)
    )
    breath = sosfilt(butter(2, [330, 900], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(count))
    sig = (sig + 0.18 * breath) * env * gain
    buf_l[i0:i0 + count] += sig * 0.88
    buf_r[i0:i0 + count] += sig * 0.66


def add_bell(buf_l: np.ndarray, buf_r: np.ndarray, start_s: float, dur_s: float,
             gain: float, rng: np.random.Generator, sr: int) -> None:
    i0 = int(start_s * sr)
    if i0 >= len(buf_l):
        return
    count = min(int(dur_s * sr), len(buf_l) - i0)
    bt = np.linspace(0.0, dur_s, count, endpoint=False)
    partials = [(196.0, 1.00, 1.05), (398.0, 0.50, 1.85), (563.0, 0.33, 2.55),
                (821.0, 0.20, 3.85), (1108.0, 0.11, 5.30)]
    sig = np.zeros(count, dtype=np.float64)
    for freq, amp, decay in partials:
        sig += amp * np.sin(2 * np.pi * freq * bt) * np.exp(-decay * bt)
    sig += np.exp(-85.0 * bt) * rng.standard_normal(count) * 0.16
    sig *= gain
    buf_l[i0:i0 + count] += sig * 0.94
    buf_r[i0:i0 + count] += sig * 0.80


def add_cup_setdown(buf_l: np.ndarray, buf_r: np.ndarray, land_s: float, gain: float,
                    final: bool, rng: np.random.Generator, sr: int) -> None:
    slide_dur = 0.16
    si = max(0, int((land_s - slide_dur) * sr))
    sc = min(int(slide_dur * sr), len(buf_l) - si)
    if sc > 0:
        st = np.linspace(0.0, slide_dur, sc, endpoint=False)
        slide = sosfilt(butter(2, [650, 2100], btype="bandpass", fs=sr, output="sos"), rng.standard_normal(sc))
        slide *= np.sin(np.pi * st / slide_dur) ** 1.4
        buf_l[si:si + sc] += slide * gain * 0.10
        buf_r[si:si + sc] += slide * gain * 0.13
    i0 = int(land_s * sr)
    if i0 >= len(buf_l):
        return
    count = min(int(0.55 * sr), len(buf_l) - i0)
    ct = np.linspace(0.0, 0.55, count, endpoint=False)
    f1, f2, f3 = (1210.0, 1870.0, 118.0) if final else (1580.0, 2360.0, 174.0)
    sig = (
        0.68 * np.sin(2 * np.pi * f1 * ct) * np.exp(-25.0 * ct)
        + 0.40 * np.sin(2 * np.pi * f2 * ct) * np.exp(-39.0 * ct)
        + 0.50 * np.sin(2 * np.pi * f3 * ct) * np.exp(-19.0 * ct)
    ) * (gain * (1.25 if final else 1.0))
    buf_l[i0:i0 + count] += sig * 0.78
    buf_r[i0:i0 + count] += sig * 1.00


def add_boom(buf_l: np.ndarray, buf_r: np.ndarray, start_s: float, gain: float,
             dur_s: float, sr: int) -> None:
    i0 = int(start_s * sr)
    if i0 >= len(buf_l):
        return
    count = min(int(dur_s * sr), len(buf_l) - i0)
    bt = np.linspace(0.0, dur_s, count, endpoint=False)
    freq = 64.0 * np.exp(-0.65 * bt) + 31.0
    phase = 2 * np.pi * np.cumsum(freq) / sr
    sig = np.sin(phase) * np.exp(-1.7 * bt) * gain
    buf_l[i0:i0 + count] += sig
    buf_r[i0:i0 + count] += sig


def build_audio_mix(
    *,
    vo_path: Path,
    storyboard: dict[str, Any],
    style: dict[str, Any],
    output_dir: Path,
) -> dict[str, Any]:
    """Build the master mix. Legacy timeline matches the accepted 35s mix; generic follows the VO."""
    output_dir.mkdir(parents=True, exist_ok=True)
    audio = storyboard.get("audio", {})
    cfg = style.get("audio", {})
    sr = int(cfg.get("sample_rate", 48000))
    duration_s = float(storyboard.get("timing", {}).get("duration_s", audio.get("duration_s", 0.0)))
    if duration_s <= 0:
        raise TemplateError("Storyboard has no positive duration for audio.")
    n = int(round(sr * duration_s))
    mode = audio.get("mode", "follow_voiceover")
    tempo = float(audio.get("tempo", cfg.get("voice_tempo", 1.0)))

    if abs(tempo - 1.0) > 1e-6:
        vo_fast = output_dir / "vo_tempo.wav"
        proc = run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(vo_path),
            "-filter:a", f"atempo={tempo}", "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(vo_fast),
        ])
        if proc.returncode != 0:
            raise TemplateError(f"ffmpeg atempo failed: {proc.stderr[-500:]}")
        _, vo_raw = wavfile.read(str(vo_fast))
    else:
        vo_wav = output_dir / "vo_source.wav"
        proc = run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(vo_path),
            "-ar", str(sr), "-ac", "1", "-c:a", "pcm_s16le", str(vo_wav),
        ])
        if proc.returncode != 0:
            raise TemplateError(f"ffmpeg voice decode failed: {proc.stderr[-500:]}")
        _, vo_raw = wavfile.read(str(vo_wav))
    if vo_raw.ndim > 1:
        vo_raw = vo_raw[:, 0]
    vo_fast_f = vo_raw.astype(np.float64) / 32768.0
    vo_fast_f = sosfilt(butter(2, 62, btype="highpass", fs=sr, output="sos"), vo_fast_f)

    vo_buf = np.zeros(n, dtype=np.float64)
    speech_mask = np.zeros(n, dtype=np.float64)
    pos = 0.0
    if mode == "legacy_explicit_timeline":
        groups = audio.get("groups", [])
        gaps = [float(g) for g in audio.get("gaps", [])]
        for idx, group in enumerate(groups):
            _name, raw_start, raw_end = group[0], float(group[1]), float(group[2])
            pos += gaps[idx] if idx < len(gaps) else float(audio.get("lead_in_s", 0.08))
            new_start = pos
            new_dur = (raw_end - raw_start) / tempo
            new_end = new_start + new_dur
            pos = new_end
            src_a = int(round((raw_start / tempo) * sr))
            src_b = int(round((raw_end / tempo) * sr))
            segment = vo_fast_f[src_a:src_b].copy()
            dst_a = int(round(new_start * sr))
            dst_b = min(n, dst_a + len(segment))
            if dst_b <= dst_a:
                continue
            segment = segment[: dst_b - dst_a]
            fade = min(int(0.006 * sr), len(segment) // 4)
            if fade > 0:
                segment[:fade] *= np.linspace(0.0, 1.0, fade)
                segment[-fade:] *= np.linspace(1.0, 0.0, fade)
            vo_buf[dst_a:dst_b] += segment
            speech_mask[dst_a:dst_b] = 1.0
    else:
        count = min(len(vo_fast_f), n)
        vo_buf[:count] = vo_fast_f[:count]
        speech_mask[:count] = 1.0

    rng = np.random.default_rng(int(cfg.get("bed", {}).get("seed", 35)))
    t = np.linspace(0.0, duration_s, n, endpoint=False)
    lfo1 = 0.70 + 0.30 * np.sin(2 * np.pi * 0.055 * t + 0.2)
    lfo2 = 0.72 + 0.28 * np.sin(2 * np.pi * 0.033 * t + 1.1)
    drone_l = (
        0.46 * np.sin(2 * np.pi * 49.00 * t)
        + 0.30 * np.sin(2 * np.pi * 73.42 * t + 0.25 * np.sin(2 * np.pi * 0.10 * t))
        + 0.18 * np.sin(2 * np.pi * 98.00 * t) * lfo2
    ) * lfo1
    drone_r = (
        0.46 * np.sin(2 * np.pi * 49.34 * t + 0.35)
        + 0.30 * np.sin(2 * np.pi * 73.00 * t + 0.22 * np.sin(2 * np.pi * 0.09 * t))
        + 0.18 * np.sin(2 * np.pi * 98.42 * t + 0.7) * lfo2
    ) * lfo1
    wind_l = sosfilt(butter(4, [115, 560], btype="bandpass", fs=sr, output="sos"),
                     rng.standard_normal(n)) * (0.43 + 0.32 * np.sin(2 * np.pi * 0.08 * t + 0.4))
    wind_r = sosfilt(butter(4, [115, 560], btype="bandpass", fs=sr, output="sos"),
                     rng.standard_normal(n)) * (0.43 + 0.32 * np.sin(2 * np.pi * 0.07 * t + 1.5))
    bed_l = float(cfg.get("bed", {}).get("drone_gain", 0.085)) * drone_l + float(cfg.get("bed", {}).get("wind_gain", 0.048)) * wind_l
    bed_r = float(cfg.get("bed", {}).get("drone_gain", 0.085)) * drone_r + float(cfg.get("bed", {}).get("wind_gain", 0.048)) * wind_r

    for cue in audio.get("cues", []):
        kind = cue.get("type")
        at = float(cue.get("at", 0.0))
        gain = float(cue.get("gain", 0.1))
        if kind == "whistle":
            add_whistle(bed_l, bed_r, at, float(cue.get("duration_s", 3.25)), gain, rng, sr)
        elif kind == "bell":
            add_bell(bed_l, bed_r, at, float(cue.get("duration_s", 4.35)), gain, rng, sr)
        elif kind == "cup_landing":
            add_cup_setdown(bed_l, bed_r, at, gain, bool(cue.get("final", False)), rng, sr)
        elif kind == "boom":
            add_boom(bed_l, bed_r, at, gain, float(cue.get("duration_s", 1.9)), sr)

    duck_cfg = cfg.get("ducking", {})
    duck_gain = 1.0 - float(duck_cfg.get("amount", 0.34)) * _smooth_mask(
        speech_mask, float(duck_cfg.get("sigma_s", 0.085)), sr
    )
    duck_gain = np.clip(duck_gain, float(duck_cfg.get("min_gain", 0.62)), 1.0)

    env = np.ones(n, dtype=np.float64)
    fade_in_n = min(n, int(float(cfg.get("fade_in_s", 0.65)) * sr))
    fade_out_n = min(n, int(float(cfg.get("fade_out_s", 0.75)) * sr))
    if fade_in_n > 0:
        env[:fade_in_n] = np.linspace(0.0, 1.0, fade_in_n)
    if fade_out_n > 0:
        env[-fade_out_n:] = np.linspace(1.0, 0.0, fade_out_n)

    for cue in audio.get("cues", []):
        if cue.get("type") != "silence_pocket":
            continue
        a = max(0, int(float(cue.get("start", 0.0)) * sr))
        b = min(n, int(float(cue.get("end", 0.0)) * sr))
        ramp_n = min(a, int(float(cue.get("ramp_s", 0.16)) * sr), b - a, n - b)
        pocket_gain = float(cue.get("gain", 0.06))
        env[a:b] *= pocket_gain
        if ramp_n > 0:
            env[a - ramp_n:a] *= np.linspace(1.0, pocket_gain, ramp_n)
            env[b:b + ramp_n] *= np.linspace(pocket_gain, 1.0, ramp_n)

    bed_l *= env * duck_gain
    bed_r *= env * duck_gain
    voice_gain = float(cfg.get("voice_gain", 0.98))
    mix_l = vo_buf * voice_gain + bed_l
    mix_r = vo_buf * voice_gain + bed_r
    peak = max(float(np.max(np.abs(mix_l))), float(np.max(np.abs(mix_r))), 1e-9)
    target_peak = 10 ** (-0.6 / 20.0)
    if peak > target_peak:
        scale = target_peak / peak
        mix_l *= scale
        mix_r *= scale

    stereo = np.stack([mix_l, mix_r], axis=1)
    raw_wav = output_dir / "master_mix_raw.wav"
    out_wav = output_dir / "master_mix.wav"
    wavfile.write(str(raw_wav), sr, np.clip(stereo * 32767.0, -32768, 32767).astype(np.int16))
    loudnorm = str(cfg.get("loudnorm", "I=-15:TP=-0.6:LRA=9"))
    proc = run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(raw_wav),
        "-af", f"loudnorm={loudnorm}", "-ar", str(sr), "-ac", "2", "-c:a", "pcm_s16le", str(out_wav),
    ])
    if proc.returncode != 0:
        raise TemplateError(f"ffmpeg loudnorm failed: {proc.stderr[-500:]}")
    return {"audio_path": str(out_wav), "duration_s": duration_s, "sample_rate": sr, "channels": 2}


class FrameRenderer:
    def __init__(
        self,
        *,
        series_root: Path,
        storyboard: dict[str, Any],
        style: dict[str, Any],
        layer_cache_dir: Path | None = None,
    ) -> None:
        self.series_root = series_root
        self.storyboard = storyboard
        self.style = style
        self.layer_cache_dir = Path(layer_cache_dir) if layer_cache_dir else None
        self.width, self.height = canvas_size(style)
        self.fps = int(style["resolution"].get("fps", 30))
        self.fonts = FontBook(series_root, style)
        self.timing_mode = str(storyboard.get("timing", {}).get("mode", "follow_voiceover"))
        self.shots = storyboard.get("shots", [])
        self.overlays = storyboard.get("overlays", [])
        self.caption_events = build_caption_events(storyboard.get("captions", []), style, self.fonts)
        self._bg_cache: dict[tuple[str, str], Image.Image] = {}
        self._portrait_cache: dict[tuple[str, bool], Image.Image] = {}
        self._prepare_grade()

    def _prepare_grade(self) -> None:
        grade = self.style.get("effects", {}).get("grade", {})
        self.grade_cfg = {
            "input_black": float(grade.get("input_black", 2.0)),
            "input_range": float(grade.get("input_range", 253.0)),
            "gamma": float(grade.get("gamma", 0.965)),
            "contrast": float(grade.get("contrast", 1.055)),
            "pivot": float(grade.get("pivot", 0.5)),
            "saturation": float(grade.get("saturation", 0.95)),
        }
        vig = self.style.get("effects", {}).get("vignette", {})
        yy, xx = np.mgrid[0:self.height, 0:self.width]
        cx, cy = self.width / 2.0, self.height * 0.50
        radius_x = self.width * float(vig.get("radius", 0.62))
        radius_y = self.height * float(vig.get("radius", 0.62))
        dist = np.sqrt(((xx - cx) / radius_x) ** 2 + ((yy - cy) / radius_y) ** 2)
        strength = float(vig.get("strength", 0.50))
        minimum = float(vig.get("min", 0.40))
        power = float(vig.get("power", 2.0))
        self.vignette = np.clip(1.0 - strength * (dist ** power), minimum, 1.0).astype(np.float32)[:, :, None]
        grain = self.style.get("effects", {}).get("grain", {})
        self.grain_seed = int(grain.get("seed", 35))
        self.grain_sigma = float(grain.get("sigma", 1.9))
        self.grain_patterns = int(grain.get("patterns", 6))
        self.grain_downscale = int(grain.get("downscale", 2))
        rng = np.random.default_rng(self.grain_seed)
        h2 = max(1, self.height // self.grain_downscale)
        w2 = max(1, self.width // self.grain_downscale)
        self.grains = [
            np.repeat(np.repeat(rng.normal(0.0, self.grain_sigma, (h2, w2, 1)).astype(np.float32),
                                self.grain_downscale, axis=0),
                      self.grain_downscale, axis=1)[: self.height, : self.width]
            for _ in range(self.grain_patterns)
        ]
        flicker = self.style.get("effects", {}).get("flicker", {})
        self.flicker_cfg = {
            "base": float(flicker.get("base", 0.994)),
            "amplitude": float(flicker.get("amplitude", 0.006)),
            "speed": float(flicker.get("speed", 5.4)),
            "phase": float(flicker.get("phase", 0.4)),
        }

    def _scene_key(self, shot: dict[str, Any]) -> str:
        return hashlib.sha1(json.dumps(shot.get("scene", {}), sort_keys=True).encode("utf-8")).hexdigest()

    def _layer_cache_key(self, shot: dict[str, Any]) -> str:
        font_files: dict[str, list[int]] = {}
        for filename in sorted(set(self.style.get("fonts", {}).values())):
            path = self.fonts.font_dir / str(filename)
            if path.exists():
                stat = path.stat()
                font_files[str(filename)] = [stat.st_size, int(stat.st_mtime)]
        payload = {
            "scene": shot.get("scene", {}),
            "resolution": self.style.get("resolution", {}),
            "colours": self.style.get("colours", {}),
            "typography": self.style.get("typography", {}),
            "fonts": self.style.get("fonts", {}),
            "font_files": font_files,
            "layout": self.style.get("layout", {}),
            "effects": self.style.get("effects", {}),
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]

    def background_for(self, shot: dict[str, Any]) -> Image.Image:
        key = (str(shot.get("id", "?")), self._scene_key(shot))
        if key not in self._bg_cache:
            cached: Image.Image | None = None
            cache_path: Path | None = None
            if self.layer_cache_dir is not None:
                cache_path = self.layer_cache_dir / f"layer_{self._layer_cache_key(shot)}.png"
                if cache_path.exists():
                    try:
                        with Image.open(cache_path) as handle:
                            cached = handle.convert("RGB")
                    except Exception:
                        cached = None
            if cached is None:
                cached = build_static_background(shot.get("scene", {}), self.style, self.fonts)
                if cache_path is not None:
                    try:
                        cache_path.parent.mkdir(parents=True, exist_ok=True)
                        tmp_path = cache_path.with_suffix(".tmp.png")
                        cached.save(tmp_path, format="PNG", compress_level=1)
                        tmp_path.replace(cache_path)
                    except Exception:
                        pass
            self._bg_cache[key] = cached
        return self._bg_cache[key]

    def shot_at(self, t: float) -> dict[str, Any]:
        for shot in self.shots:
            if float(shot.get("start", 0.0)) <= t < float(shot.get("end", 0.0)):
                return shot
        return self.shots[-1]

    def _camera_params(self, shot: dict[str, Any], t: float) -> tuple[float, float, float]:
        cam = shot.get("camera", {})
        start = float(shot.get("start", 0.0))
        end = float(shot.get("end", start + 0.001))
        u = ease(clamp((t - start) / max(0.001, end - start), 0.0, 1.0))
        zoom = lerp(float(cam.get("zoom_from", 1.0)), float(cam.get("zoom_to", 1.0)), u)
        return zoom, float(cam.get("cx", 0.5)), float(cam.get("cy", 0.5))

    def _apply_camera(self, image: Image.Image, zoom: float, cx: float, cy: float) -> Image.Image:
        if zoom <= 1.001:
            return image
        width, height = image.size
        cw = width / zoom
        ch = height / zoom
        x0 = (width - cw) * clamp(cx, 0.0, 1.0)
        y0 = (height - ch) * clamp(cy, 0.0, 1.0)
        return image.crop((int(x0), int(y0), int(x0 + cw), int(y0 + ch))).resize(
            (width, height), Image.Resampling.BICUBIC
        )

    def _grade(self, arr: np.ndarray, t: float, fi: int) -> np.ndarray:
        cfg = self.grade_cfg
        x = np.clip((arr - cfg["input_black"]) / cfg["input_range"], 0.0, 1.0)
        x = np.power(x, cfg["gamma"])
        x = np.clip((x - cfg["pivot"]) * cfg["contrast"] + cfg["pivot"], 0.0, 1.0)
        luma = (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2])[..., None]
        x = luma + (x - luma) * cfg["saturation"]
        arr = np.clip(x * 255.0, 0.0, 255.0)
        fl = self.flicker_cfg
        flicker = fl["base"] + fl["amplitude"] * math.sin(t * fl["speed"] + fl["phase"])
        arr = arr * self.vignette * flicker + self.grains[fi % len(self.grains)]
        return np.clip(arr, 0.0, 255.0)

    def render(self, t: float, fi: int) -> Image.Image:
        shot = self.shot_at(t)
        bg = self.background_for(shot)
        scene_type = shot.get("scene", {}).get("type")
        if scene_type == "character_portrait":
            base = render_scene(shot.get("scene", {}), t, shot, self.timing_mode, self.style, self.fonts, bg)
        else:
            base = render_scene(shot.get("scene", {}), t, shot, self.timing_mode, self.style, self.fonts, bg)
        zoom, cx, cy = self._camera_params(shot, t)
        frame = self._apply_camera(base, zoom, cx, cy)
        arr = self._grade(np.asarray(frame, dtype=np.float32), t, fi)
        frame = Image.fromarray(arr.astype(np.uint8), "RGB").convert("RGBA")

        overlay = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        for ov in self.overlays:
            if ov.get("type") in {"title", "serial_bug", "big_count", "time_badge"}:
                draw_overlay(draw, ov, t, self.style, self.fonts)
        for event in self.caption_events:
            if float(event["start"]) <= t < float(event["end"]):
                draw_caption_event(draw, event, t, self.style, self.width)
                break
        frame = Image.alpha_composite(frame, overlay).convert("RGB")

        fade_in_end = 0.0
        fade_out_start = None
        fade_out_end = None
        for ov in self.overlays:
            if ov.get("type") == "fade_in":
                fade_in_end = max(fade_in_end, float(ov.get("end", 0.0)))
            elif ov.get("type") == "fade_out":
                fade_out_start = float(ov.get("start", 0.0))
                fade_out_end = float(ov.get("end", 0.0))
        if (fade_in_end > 0 and t < fade_in_end) or (fade_out_start is not None and t > fade_out_start):
            arr = np.asarray(frame, dtype=np.float32)
            if fade_in_end > 0 and t < fade_in_end:
                arr *= clamp(t / fade_in_end, 0.0, 1.0)
            if fade_out_start is not None and fade_out_end is not None and t > fade_out_start:
                arr *= clamp(1.0 - (t - fade_out_start) / max(0.001, fade_out_end - fade_out_start), 0.0, 1.0)
            frame = Image.fromarray(np.clip(arr, 0.0, 255.0).astype(np.uint8), "RGB")
        return frame
