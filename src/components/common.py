from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw, ImageFont

try:  # OpenCV is optional; PIL is the deterministic fallback.
    import cv2  # type: ignore
except Exception:  # pragma: no cover - exercised only when OpenCV is absent
    cv2 = None


def hexrgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def palette(style: dict[str, Any]) -> dict[str, tuple[int, int, int]]:
    return {key: hexrgb(value) for key, value in style.get("colours", {}).items()}


def canvas_size(style: dict[str, Any]) -> tuple[int, int]:
    res = style["resolution"]
    return int(res["width"]), int(res["height"])


def type_size(style: dict[str, Any], key: str, default: int) -> int:
    return int(style.get("typography", {}).get(key, default))


def sky_base(style: dict[str, Any], horizon: float, moon: tuple[float, float, float]) -> Image.Image:
    width, height = canvas_size(style)
    cols = palette(style)
    image = Image.new("RGB", (width, height), cols.get("night", hexrgb("#090B13")))
    image = draw_night_sky(
        image,
        cols,
        horizon,
        moon,
        seed=int(style.get("effects", {}).get("grain", {}).get("seed", 35)) + 1889,
    )
    image = draw_mountains(image, horizon * 0.90)
    return image


def rgba(color: tuple[int, int, int], alpha: float = 255) -> tuple[int, int, int, int]:
    return (int(color[0]), int(color[1]), int(color[2]), int(max(0, min(255, alpha))))


def ease(value: float) -> float:
    value = max(0.0, min(1.0, float(value)))
    return value * value * (3.0 - 2.0 * value)


def lerp(a: float, b: float, value: float) -> float:
    return a + (b - a) * value


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def rotate_point(point: tuple[float, float], pivot: tuple[float, float], angle: float) -> tuple[float, float]:
    px, py = point
    cx, cy = pivot
    dx, dy = px - cx, py - cy
    ca, sa = math.cos(angle), math.sin(angle)
    return (cx + dx * ca - dy * sa, cy + dx * sa + dy * ca)


class FontBook:
    def __init__(self, series_root: Path, style: dict[str, Any]) -> None:
        self.font_dir = series_root / "fonts"
        self.map = style.get("fonts", {})
        self._cache: dict[tuple[str, int, int], ImageFont.FreeTypeFont] = {}

    def get(self, key: str, size: int, index: int = 0) -> ImageFont.FreeTypeFont:
        cache_key = (key, int(size), int(index))
        if cache_key not in self._cache:
            filename = self.map.get(key, key)
            path = self.font_dir / filename
            if not path.exists():
                raise FileNotFoundError(f"Required bundled font missing: {path}")
            self._cache[cache_key] = ImageFont.truetype(str(path), int(size), index=int(index))
        return self._cache[cache_key]


def composite_layer(image: Image.Image, draw_fn: Callable[[ImageDraw.ImageDraw], None]) -> Image.Image:
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    return Image.alpha_composite(image.convert("RGBA"), layer).convert("RGB")


def glow_circle(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float,
                color: tuple[int, int, int], max_alpha: float = 90, steps: int = 6) -> None:
    for step in range(steps, 0, -1):
        frac = step / steps
        rr = max(1, int(radius * frac))
        alpha = int(max_alpha * ((1.0 - frac) + 0.18) ** 1.55)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=rgba(color, alpha))


def glow_rect(draw: ImageDraw.ImageDraw, box: tuple[float, float, float, float], radius: float,
              color: tuple[int, int, int], max_alpha: float = 80, steps: int = 6, grow_px: int = 18) -> None:
    x0, y0, x1, y1 = box
    for step in range(steps, 0, -1):
        grow = step * grow_px
        alpha = int(max_alpha * ((1.0 - step / (steps + 0.5)) + 0.14) ** 1.5)
        draw.rounded_rectangle(
            [x0 - grow, y0 - grow, x1 + grow, y1 + grow],
            radius=radius + grow,
            fill=rgba(color, alpha),
        )


def apply_camera(image: Image.Image, zoom: float = 1.0, cx: float = 0.5, cy: float = 0.5) -> Image.Image:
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


def camera_array(arr: np.ndarray, zoom: float = 1.0, cx: float = 0.5, cy: float = 0.5) -> np.ndarray:
    """Uniformly zoom a landscape frame without changing the base composition."""
    if zoom <= 1.001:
        return arr
    height, width = arr.shape[:2]
    if cv2 is not None:
        cw = width / zoom
        ch = height / zoom
        x0 = (width - cw) * clamp(cx, 0.0, 1.0)
        y0 = (height - ch) * clamp(cy, 0.0, 1.0)
        matrix = np.array([[zoom, 0.0, -x0 * zoom], [0.0, zoom, -y0 * zoom]], dtype=np.float32)
        return cv2.warpAffine(
            arr,
            matrix,
            (width, height),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_REPLICATE,
        )
    return np.asarray(apply_camera(Image.fromarray(arr, "RGB"), zoom, cx, cy))


def draw_pine(draw: ImageDraw.ImageDraw, x: float, base_y: float, height: float, width: float,
              color: tuple[int, int, int]) -> None:
    trunk_w = max(12, int(width * 0.13))
    draw.rectangle([x - trunk_w / 2, base_y - height * 0.30, x + trunk_w / 2, base_y], fill=color)
    tiers = 5
    for tier in range(tiers):
        frac = tier / (tiers - 1)
        top_y = base_y - height + height * 0.12 * tier
        bottom_y = base_y - height * 0.62 + height * 0.13 * tier
        half_w = width * (0.26 + 0.24 * frac)
        draw.polygon([(x, top_y), (x - half_w, bottom_y), (x + half_w, bottom_y)], fill=color)


def draw_moon(image: Image.Image, palette_cols: dict[str, tuple[int, int, int]],
              cx: float, cy: float, radius: float, alpha: float = 255) -> Image.Image:
    bone = palette_cols.get("bone", hexrgb("#CFCCC4"))
    fog = palette_cols.get("fog", hexrgb("#A3AEB2"))

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        glow_circle(draw, cx, cy, radius * 2.9, fog, max_alpha=42, steps=7)
        draw.ellipse(
            [cx - radius, cy - radius, cx + radius, cy + radius],
            fill=rgba(bone, alpha),
            outline=rgba(hexrgb("#EAEAE8"), alpha),
            width=max(2, int(radius / 29)),
        )
        draw.ellipse(
            [cx - radius * 0.42, cy - radius * 0.20, cx - radius * 0.16, cy + radius * 0.03],
            fill=rgba(hexrgb("#A7A7A4"), alpha * 0.55),
        )
        draw.ellipse(
            [cx + radius * 0.12, cy + radius * 0.18, cx + radius * 0.40, cy + radius * 0.41],
            fill=rgba(hexrgb("#B7B5B0"), alpha * 0.45),
        )

    return composite_layer(image, _draw)


def draw_night_sky(image: Image.Image, palette_cols: dict[str, tuple[int, int, int]],
                   horizon: float, moon: tuple[float, float, float], seed: int = 1924) -> Image.Image:
    width, height = image.size
    draw = ImageDraw.Draw(image)
    top = hexrgb("#070B14")
    mid = hexrgb("#142237")
    low = hexrgb("#0A111C")
    for y in range(min(height, int(horizon))):
        if y < horizon * 0.62:
            f = y / max(1.0, horizon * 0.62)
            col = tuple(int(lerp(top[i], mid[i], f)) for i in range(3))
        else:
            f = (y - horizon * 0.62) / max(1.0, horizon * 0.38)
            col = tuple(int(lerp(mid[i], low[i], f)) for i in range(3))
        draw.line([(0, y), (width, y)], fill=col)

    rng = np.random.default_rng(seed)
    star_layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sd = ImageDraw.Draw(star_layer)
    star_count = int(round(85 * width / 1080))
    for _ in range(star_count):
        sx = int(rng.uniform(18, width - 18))
        sy = int(rng.uniform(20, max(21, int(horizon * 0.62))))
        sr = int(rng.choice([1, 1, 1, 2]))
        alpha = int(rng.uniform(45, 125))
        sd.ellipse([sx - sr, sy - sr, sx + sr, sy + sr], fill=rgba(hexrgb("#DDE4E7"), alpha))
    image = Image.alpha_composite(image.convert("RGBA"), star_layer).convert("RGB")
    return draw_moon(image, palette_cols, moon[0], moon[1], moon[2])


def draw_mountains(image: Image.Image, horizon: float) -> Image.Image:
    width, height = image.size
    draw = ImageDraw.Draw(image)
    far = hexrgb("#162432")
    near = hexrgb("#0D1620")
    draw.polygon(
        [
            (0, horizon + height * 0.07), (0, horizon - height * 0.09),
            (width * 0.16, horizon - height * 0.19), (width * 0.32, horizon - height * 0.11),
            (width * 0.48, horizon - height * 0.23), (width * 0.65, horizon - height * 0.12),
            (width * 0.82, horizon - height * 0.22), (width, horizon - height * 0.11),
            (width, height), (0, height),
        ],
        fill=far,
    )
    draw.polygon(
        [
            (0, horizon + height * 0.23), (0, horizon + height * 0.09),
            (width * 0.18, horizon + height * 0.025), (width * 0.37, horizon + height * 0.11),
            (width * 0.56, horizon + height * 0.015), (width * 0.75, horizon + height * 0.10),
            (width * 0.93, horizon + height * 0.04), (width, horizon + height * 0.10),
            (width, height), (0, height),
        ],
        fill=near,
    )
    return image


def draw_fog_layer(image: Image.Image, y_base: float, alpha: float = 45, phase: float = 0.0,
                   height: float = 180, color: str = "#A3AEB2") -> Image.Image:
    width, _ = image.size
    col = hexrgb(color)
    fog_w = width * 0.58
    spacing = fog_w * 0.43

    def _draw(draw: ImageDraw.ImageDraw) -> None:
        for row in range(3):
            y = y_base + row * height * 0.26
            for i, x in enumerate(np.arange(-fog_w * 0.5, width + fog_w * 0.5, spacing)):
                shift = fog_w * 0.145 * math.sin(phase + i * 0.9 + row * 0.7)
                draw.ellipse(
                    [x + shift, y - height / 2, x + shift + fog_w, y + height / 2],
                    fill=rgba(col, max(8, alpha - row * 8)),
                )

    return composite_layer(image, _draw)


def draw_number_badge(draw: ImageDraw.ImageDraw, cx: float, cy: float, number: int | str,
                      radius: float, color: tuple[int, int, int], font: ImageFont.FreeTypeFont,
                      outline: tuple[int, int, int], fill: tuple[int, int, int] | None = None,
                      width: int = 5) -> None:
    draw.ellipse(
        [cx - radius, cy - radius, cx + radius, cy + radius],
        fill=rgba(fill or hexrgb("#11141D"), 255),
        outline=rgba(color, 255),
        width=width,
    )
    text = str(number)
    bb = draw.textbbox((0, 0), text, font=font)
    draw.text(
        (cx - (bb[2] - bb[0]) / 2, cy - (bb[3] - bb[1]) / 2 - radius * 0.16),
        text,
        font=font,
        fill=color,
    )

