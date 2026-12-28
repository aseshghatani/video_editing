from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw

from .common import (
    canvas_size,
    clamp,
    composite_layer,
    draw_fog_layer,
    draw_pine,
    glow_circle,
    hexrgb,
    palette,
    rgba,
    sky_base,
)
from .scenes_verandah import draw_cup, draw_steam_layer


def build_single_cup_background(style: dict[str, Any], params: dict[str, Any] | None = None) -> Image.Image:
    image = sky_base(style, horizon=690, moon=(380, 184, 82))
    draw = ImageDraw.Draw(image)
    for x, base_y, h, w, col in [
        (90, 802, 430, 200, hexrgb("#091316")),
        (188, 806, 290, 148, hexrgb("#0D1B1E")),
        (1730, 806, 320, 158, hexrgb("#0D1B1E")),
        (1830, 808, 450, 210, hexrgb("#091316")),
    ]:
        draw_pine(draw, x, base_y, h, w, col)
    image = draw_fog_layer(image, 584, alpha=34, phase=0.9, height=210)
    return image


def _draw_silhouette_landscape(draw: ImageDraw.ImageDraw, cx: float, head_y: float, scale: float,
                               color: tuple[int, int, int], bottom_y: float = 786.0) -> None:
    head_r = 55 * scale
    draw.ellipse([cx - head_r, head_y - head_r * 1.15,
                  cx + head_r, head_y + head_r * 1.15], fill=color)
    draw.rectangle([cx - 25 * scale, head_y + head_r * 0.7,
                    cx + 25 * scale, head_y + head_r * 1.75], fill=color)
    draw.polygon(
        [(cx - 145 * scale, bottom_y), (cx - 118 * scale, head_y + 118 * scale),
         (cx - 45 * scale, head_y + 80 * scale), (cx + 45 * scale, head_y + 80 * scale),
         (cx + 118 * scale, head_y + 118 * scale), (cx + 145 * scale, bottom_y)],
        fill=color,
    )
    arm_bottom = min(bottom_y, 760.0)
    draw.polygon(
        [(cx - 118 * scale, head_y + 120 * scale), (cx - 160 * scale, arm_bottom),
         (cx - 124 * scale, arm_bottom), (cx - 92 * scale, head_y + 140 * scale)],
        fill=color,
    )
    draw.polygon(
        [(cx + 118 * scale, head_y + 120 * scale), (cx + 160 * scale, arm_bottom),
         (cx + 124 * scale, arm_bottom), (cx + 92 * scale, head_y + 140 * scale)],
        fill=color,
    )


def add_silhouette_eyes(image: Image.Image, cx: float, head_y: float, scale: float,
                        alpha: float, cols: dict[str, tuple[int, int, int]]) -> Image.Image:
    if alpha <= 0.01:
        return image

    def _draw(layer: ImageDraw.ImageDraw) -> None:
        glow_circle(layer, cx, head_y - 5 * scale, 190 * scale,
                    cols["bone"], max_alpha=int(24 * alpha), steps=5)
        for side in (-1, 1):
            ex = cx + side * 20 * scale
            ey = head_y - 5 * scale
            layer.ellipse([ex - 10 * scale, ey - 7 * scale, ex + 10 * scale, ey + 7 * scale],
                          fill=rgba(hexrgb("#EAEAE8"), 245 * alpha),
                          outline=rgba(cols["outline"], 255 * alpha),
                          width=max(2, int(3 * scale)))
            layer.ellipse([ex - 3.5 * scale, ey - 3.5 * scale,
                           ex + 3.5 * scale, ey + 3.5 * scale],
                          fill=rgba(hexrgb("#0B0C10"), 255 * alpha))

    return composite_layer(image, _draw)


def render_single_cup_scene(style: dict[str, Any], t: float, params: dict[str, Any],
                            shot: dict[str, Any], timing_mode: str,
                            bg: Image.Image | None = None) -> Image.Image:
    cols = palette(style)
    image = (bg.copy() if bg is not None else build_single_cup_background(style, params)).convert("RGB")
    draw = ImageDraw.Draw(image)
    stage = int(params.get("stage", 0))
    if stage == 0:
        head_y, scale, sil_col = 408.0, 0.92, hexrgb("#080C13")
        fog_alpha, eye_alpha, dry = 62, 0.0, False
    elif stage == 1:
        head_y, scale, sil_col = 378.0, 1.08, hexrgb("#06090F")
        fog_alpha = 54
        reveal_start = float(params.get("eye_reveal_start", 0.0))
        if timing_mode != "legacy_explicit_timeline":
            start = float(shot.get("start", 0.0))
            end = float(shot.get("end", start + 1.0))
            reveal_start = start + 0.42 * max(0.1, end - start)
        reveal_dur = float(params.get("eye_reveal_duration", 0.55))
        eye_alpha = clamp((t - reveal_start) / max(0.01, reveal_dur), 0.0, 1.0)
        dry = False
    else:
        head_y, scale, sil_col = 350.0, 1.22, hexrgb("#05070B")
        fog_alpha, eye_alpha, dry = 44, 1.0, True

    _draw_silhouette_landscape(draw, 960, head_y, scale, sil_col, bottom_y=786)
    image = draw_fog_layer(image, 642, alpha=fog_alpha, phase=t * 0.22, height=205)
    image = add_silhouette_eyes(image, 960, head_y, scale, eye_alpha, cols)

    draw = ImageDraw.Draw(image)
    width, height = canvas_size(style)
    draw.rectangle([0, 858, width, height], fill=hexrgb("#090E15"))
    draw.rounded_rectangle([0, 744, width, 806], radius=8,
                           fill=hexrgb("#5B3B2A"), outline=cols["outline"], width=10)
    draw.rounded_rectangle([0, 798, width, 862], radius=8,
                           fill=hexrgb("#3A261E"), outline=cols["outline"], width=10)
    draw.line([(0, 762), (width, 762)], fill=hexrgb("#7B533B"), width=5)
    for x in range(60, width, 172):
        draw.rectangle([x, 856, x + 28, height], fill=hexrgb("#201714"),
                       outline=cols["outline"], width=6)
    draw_cup(draw, 960, 756, 1.62, cols, tea=not dry, dry=dry)
    if not dry:
        image = draw_steam_layer(image, [(960, 756 - 172 * 1.62, 1.62)], t, alpha=50)
    return image

