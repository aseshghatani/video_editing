from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw

from .common import (
    FontBook,
    canvas_size,
    clamp,
    composite_layer,
    draw_fog_layer,
    draw_number_badge,
    draw_pine,
    ease,
    glow_circle,
    hexrgb,
    palette,
    rgba,
    rotate_point,
    sky_base,
    type_size,
)


BELL_PIVOT = (960.0, 296.0)


def build_bell_background(style: dict[str, Any], params: dict[str, Any] | None = None) -> Image.Image:
    width, _ = canvas_size(style)
    cols = palette(style)
    outline = cols["outline"]
    image = sky_base(style, horizon=704, moon=(410, 186, 84))
    image = draw_fog_layer(image, 610, alpha=44, phase=0.8, height=190)
    draw = ImageDraw.Draw(image)
    for x, base_y, h, w, col in [
        (92, 806, 420, 195, hexrgb("#091316")),
        (188, 818, 300, 150, hexrgb("#0D1B1E")),
        (1730, 818, 320, 160, hexrgb("#0D1B1E")),
        (1830, 808, 445, 205, hexrgb("#091316")),
    ]:
        draw_pine(draw, x, base_y, h, w, col)
    draw.rectangle([0, 66, width, 178], fill=hexrgb("#33231C"), outline=outline, width=10)
    draw.rectangle([0, 82, width, 112], fill=hexrgb("#4B3428"))
    for x in range(62, width, 170):
        draw.line([(x, 116), (x + 22, 172)], fill=hexrgb("#231813"), width=6)
    draw.rectangle([0, 170, width, 202], fill=hexrgb("#211713"), outline=outline, width=8)
    draw.rectangle([942, 200, 978, 294], fill=hexrgb("#25272B"), outline=outline, width=6)
    draw.rectangle([904, 270, 1016, 300], fill=hexrgb("#33363A"), outline=outline, width=6)
    for y in range(208, 268, 22):
        draw.line([(948, y), (972, y + 9)], fill=hexrgb("#6B6F72"), width=3)
    image = draw_fog_layer(image, 648, alpha=30, phase=2.0, height=170)
    return image


def render_bell_scene(style: dict[str, Any], t: float, toll_time: float, ring_until: float,
                      rest_swing: float = 1.1, bg: Image.Image | None = None) -> Image.Image:
    cols = palette(style)
    outline = cols["outline"]
    image = (bg.copy() if bg is not None else build_bell_background(style)).convert("RGB")
    draw = ImageDraw.Draw(image)
    pivot = BELL_PIVOT
    if t >= toll_time:
        dt = t - toll_time
        angle = math.radians(8.0) * math.sin(dt * 4.4) * math.exp(-0.34 * dt)
    else:
        angle = math.radians(1.1 * rest_swing) * math.sin(t * 1.8)

    def rp(x: float, y: float) -> tuple[float, float]:
        return rotate_point((pivot[0] + x, pivot[1] + y), pivot, angle)

    loop = [rp(-24, 12), rp(24, 12), rp(30, -16), rp(18, -38), rp(-18, -38), rp(-30, -16)]
    draw.polygon(loop, fill=hexrgb("#3C3F42"), outline=outline, width=8)
    clap_x, clap_y = rp(0, 350)
    draw.ellipse([clap_x - 27, clap_y - 27, clap_x + 27, clap_y + 27],
                 fill=hexrgb("#191B1E"), outline=outline, width=7)
    body = [rp(-28, 26), rp(28, 26), rp(66, 92), rp(84, 188), rp(132, 270), rp(176, 312),
            rp(172, 344), rp(-172, 344), rp(-176, 312), rp(-132, 270), rp(-84, 188), rp(-66, 92)]
    draw.polygon(body, fill=hexrgb("#4B4E50"), outline=outline, width=11)
    draw.polygon([rp(-82, 192), rp(-62, 194), rp(-46, 268), rp(-94, 266)], fill=hexrgb("#706F69"))
    draw.polygon([rp(-100, 270), rp(100, 270), rp(116, 296), rp(-116, 296)], fill=hexrgb("#5F4230"))
    shadow = [rp(20, 38), rp(60, 94), rp(76, 188), rp(124, 272), rp(166, 316), rp(156, 336),
              rp(42, 336), rp(42, 240), rp(30, 152)]
    draw.polygon(shadow, fill=hexrgb("#3A3D40"))
    draw.polygon(body, outline=outline, width=11)
    lip = [rp(-178, 310), rp(178, 310), rp(198, 356), rp(176, 378), rp(-176, 378), rp(-198, 356)]
    draw.polygon(lip, fill=hexrgb("#3D4043"), outline=outline, width=9)
    cx1, cy1 = rp(-104, 120)
    cx2, cy2 = rp(104, 120)
    draw.line([(cx1, cy1), (cx2, cy2)], fill=hexrgb("#6A6E70"), width=7)

    if toll_time <= t <= ring_until:
        dt = t - toll_time
        span = max(0.01, ring_until - toll_time)
        fade = clamp(1.0 - dt / span, 0.0, 1.0)

        def _arcs(layer: ImageDraw.ImageDraw) -> None:
            for idx in range(3):
                r = 300 + idx * 72 + dt * 115
                alpha = int((90 - idx * 20) * fade)
                for start, end in ((202, 338), (22, 158)):
                    layer.arc([960 - r, 530 - r, 960 + r, 530 + r], start, end,
                              fill=rgba(cols["amber"], alpha), width=6)
            glow_circle(layer, 960, 480, 340, cols["amber"], max_alpha=int(50 * fade), steps=6)

        image = composite_layer(image, _arcs)
    return image


def draw_cup(draw: ImageDraw.ImageDraw, cx: float, base_y: float, scale: float,
             cols: dict[str, tuple[int, int, int]], tea: bool = True, dry: bool = False) -> None:
    w = 150.0 * scale
    h = 172.0 * scale
    top = base_y - h
    half_top = w / 2.0
    half_bot = w * 0.39
    outline = cols["outline"]
    draw.ellipse([cx - half_top * 0.95, base_y - 10 * scale, cx + half_top * 0.95, base_y + 18 * scale],
                 fill=hexrgb("#120C0B"))
    handle_box = [cx + half_top - 10 * scale, top + h * 0.23,
                  cx + half_top + 88 * scale, top + h * 0.70]
    draw.arc(handle_box, -82, 88, fill=outline, width=max(8, int(19 * scale)))
    draw.arc(handle_box, -80, 86, fill=hexrgb("#42515A"), width=max(4, int(10 * scale)))
    draw.arc(handle_box, -68, 42, fill=hexrgb("#6C7C83"), width=max(2, int(4 * scale)))
    body = [
        (cx - half_top, top + 12 * scale), (cx + half_top, top + 12 * scale),
        (cx + half_bot, base_y - 24 * scale), (cx + half_bot - 12 * scale, base_y),
        (cx - half_bot + 12 * scale, base_y), (cx - half_bot, base_y - 24 * scale),
    ]
    draw.polygon(body, fill=hexrgb("#23333C"), outline=outline, width=max(5, int(8 * scale)))
    draw.ellipse([cx - half_bot + 4 * scale, base_y - 16 * scale, cx + half_bot - 4 * scale, base_y + 6 * scale],
                 fill=hexrgb("#23333C"), outline=outline, width=max(4, int(6 * scale)))
    if tea and not dry:
        tea_top = top + h * 0.31
        tea_poly = [
            (cx - half_top * 0.90, tea_top), (cx + half_top * 0.90, tea_top),
            (cx + half_bot * 0.90, base_y - 20 * scale), (cx + half_bot * 0.68, base_y - 4 * scale),
            (cx - half_bot * 0.68, base_y - 4 * scale), (cx - half_bot * 0.90, base_y - 20 * scale),
        ]
        draw.polygon(tea_poly, fill=hexrgb("#81301D"))
        draw.ellipse([cx - half_top * 0.89, tea_top - 12 * scale, cx + half_top * 0.89, tea_top + 12 * scale],
                     fill=hexrgb("#B34224"), outline=hexrgb("#5C2117"), width=max(3, int(5 * scale)))
        draw.ellipse([cx - half_top * 0.54, tea_top - 6 * scale, cx + half_top * 0.06, tea_top + 2 * scale],
                     fill=hexrgb("#D36A3E"))
        draw.line([(cx - half_bot * 0.54, tea_top + 26 * scale), (cx - half_bot * 0.58, base_y - 32 * scale)],
                  fill=hexrgb("#C65A35"), width=max(3, int(6 * scale)))
    elif dry:
        draw.ellipse([cx - half_bot * 0.66, base_y - 46 * scale, cx + half_bot * 0.66, base_y - 12 * scale],
                     fill=hexrgb("#151D22"), outline=hexrgb("#4C261D"), width=max(3, int(6 * scale)))
        draw.arc([cx - half_bot * 0.45, base_y - 39 * scale, cx + half_bot * 0.45, base_y - 19 * scale],
                 190, 350, fill=hexrgb("#713322"), width=max(2, int(4 * scale)))
        thumb = [cx + 10 * scale, top + 58 * scale, cx + 52 * scale, top + 108 * scale]
        draw.ellipse(thumb, fill=hexrgb("#2B2823"), outline=hexrgb("#151513"), width=max(2, int(4 * scale)))
        for off in (10, 20, 30):
            draw.arc([thumb[0] + off * scale * 0.35, thumb[1] + 8 * scale,
                      thumb[2] - off * scale * 0.30, thumb[3] - 8 * scale],
                     185, 340, fill=hexrgb("#504940"), width=max(1, int(2 * scale)))
    else:
        draw.ellipse([cx - half_bot * 0.64, base_y - 34 * scale, cx + half_bot * 0.64, base_y - 10 * scale],
                     fill=hexrgb("#12191F"))
    draw.line([(cx - half_top * 0.68, top + 36 * scale), (cx - half_bot * 0.66, base_y - 36 * scale)],
              fill=hexrgb("#73838A"), width=max(3, int(6 * scale)))
    draw.line([(cx - half_top * 0.56, top + 44 * scale), (cx - half_bot * 0.55, top + int(h * 0.56))],
              fill=hexrgb("#A6B0B1"), width=max(2, int(3 * scale)))
    draw.line(body + [body[0]], fill=outline, width=max(5, int(8 * scale)), joint="curve")
    rim_box = [cx - half_top - 4 * scale, top - 13 * scale, cx + half_top + 4 * scale, top + 19 * scale]
    draw.ellipse(rim_box, fill=hexrgb("#B88A47"), outline=outline, width=max(4, int(7 * scale)))
    inner_box = [cx - half_top + 10 * scale, top - 5 * scale, cx + half_top - 10 * scale, top + 11 * scale]
    rim_inner = hexrgb("#9B351E") if (tea and not dry) else hexrgb("#131B21")
    draw.ellipse(inner_box, fill=rim_inner, outline=outline, width=max(3, int(5 * scale)))
    draw.arc([rim_box[0] + 8 * scale, rim_box[1] + 4 * scale,
              rim_box[2] - 8 * scale, rim_box[3] - 3 * scale],
             200, 322, fill=hexrgb("#E0B365"), width=max(2, int(4 * scale)))


def draw_steam_layer(image: Image.Image, sources: list[tuple[float, float, float]],
                     t: float, alpha: float = 52) -> Image.Image:
    def _draw(draw: ImageDraw.ImageDraw) -> None:
        for idx, (cx, top_y, scale) in enumerate(sources):
            for strand in (-1, 0, 1):
                pts = []
                for j in range(9):
                    yy = top_y - 14 * scale - j * 17 * scale
                    xx = cx + strand * 23 * scale + math.sin(
                        t * 2.15 + idx * 1.1 + strand * 0.8 + j * 0.72
                    ) * (8 + j * 0.9) * scale
                    pts.append((xx, yy))
                a = int(alpha * (1.0 - abs(strand) * 0.18)
                        * (0.72 + 0.28 * math.sin(t * 1.7 + idx + strand)))
                draw.line(pts, fill=rgba(hexrgb("#D9D4C7"), max(12, a)),
                          width=max(3, int(4.5 * scale)), joint="curve")
    return composite_layer(image, _draw)


CUPS_XS = [360.0, 660.0, 960.0, 1260.0, 1560.0]
CUPS_BASE_Y = 668.0
CUPS_SCALE = 0.95
CUPS_RING_Y = 438.0


def build_cups_background(style: dict[str, Any], params: dict[str, Any] | None = None) -> Image.Image:
    width, height = canvas_size(style)
    cols = palette(style)
    outline = cols["outline"]
    image = sky_base(style, horizon=604, moon=(360, 168, 80))
    image = draw_fog_layer(image, 518, alpha=42, phase=0.5, height=170)
    draw = ImageDraw.Draw(image)
    for x, base_y, h, w, col in [
        (90, 712, 410, 190, hexrgb("#091316")),
        (184, 712, 285, 140, hexrgb("#0D1B1E")),
        (1734, 712, 310, 150, hexrgb("#0D1B1E")),
        (1828, 720, 430, 200, hexrgb("#091316")),
    ]:
        draw_pine(draw, x, base_y, h, w, col)
    draw.rounded_rectangle([60, 656, width - 60, 720], radius=16,
                           fill=hexrgb("#4D3225"), outline=outline, width=9)
    draw.rounded_rectangle([84, 669, width - 84, 708], radius=11,
                           fill=hexrgb("#37251D"), outline=hexrgb("#1B1210"), width=5)
    draw.line([(104, 676), (width - 104, 676)], fill=hexrgb("#76513B"), width=6)
    draw.rectangle([0, 716, width, height], fill=hexrgb("#0A1017"))
    draw.rounded_rectangle([0, 716, width, 786], radius=9,
                           fill=hexrgb("#3A261E"), outline=outline, width=10)
    draw.rectangle([0, 724, width, 748], fill=hexrgb("#5B3B2A"))
    draw.line([(0, 762), (width, 762)], fill=hexrgb("#271A15"), width=5)
    for x in range(54, width, 132):
        draw.rectangle([x, 782, x + 24, 850], fill=hexrgb("#31221B"), outline=outline, width=6)
        draw.line([(x + 7, 792), (x + 7, 842)], fill=hexrgb("#4A3226"), width=4)
    draw.rounded_rectangle([0, 846, width, 884], radius=8,
                           fill=hexrgb("#3A261E"), outline=outline, width=9)
    return image


def resolve_cup_times(params: dict[str, Any], shot: dict[str, Any], timing_mode: str, count: int) -> list[float]:
    if timing_mode == "legacy_explicit_timeline" and params.get("cup_times"):
        return [float(v) for v in params["cup_times"]]
    start = float(shot.get("start", 0.0))
    end = float(shot.get("end", start + max(2.0, count * 0.4)))
    duration = max(0.1, end - start)
    first = start + min(0.35, duration * 0.12)
    span = max(0.0, min(duration * 0.60, 0.48 * max(0, count - 1)))
    if count <= 1:
        return [first]
    step = span / (count - 1)
    return [first + idx * step for idx in range(count)]


def render_cups_scene(style: dict[str, Any], fonts: FontBook, t: float, params: dict[str, Any],
                      shot: dict[str, Any], timing_mode: str, bg: Image.Image | None = None) -> Image.Image:
    cols = palette(style)
    image = (bg.copy() if bg is not None else build_cups_background(style, params)).convert("RGB")
    draw = ImageDraw.Draw(image)
    count = int(params.get("count", 5))
    xs = CUPS_XS[: max(1, min(5, count))]
    land_times = resolve_cup_times(params, shot, timing_mode, len(xs))
    for cx, land_t in zip(xs, land_times):
        if t < land_t:
            continue
        p = ease(clamp((t - land_t) / 0.27, 0.0, 1.0))
        draw_cup(draw, cx, CUPS_BASE_Y + (1.0 - p) * 112.0, CUPS_SCALE, cols, tea=True, dry=False)
    steam_sources = [(cx, CUPS_BASE_Y - 172 * CUPS_SCALE, CUPS_SCALE)
                     for cx, land_t in zip(xs, land_times) if t >= land_t + 0.12]
    if steam_sources:
        image = draw_steam_layer(image, steam_sources, t, alpha=50)
    draw = ImageDraw.Draw(image)
    width, _ = canvas_size(style)
    draw.rounded_rectangle([0, 722, width, 786], radius=9,
                           fill=hexrgb("#3A261E"), outline=cols["outline"], width=10)
    draw.rectangle([0, 730, width, 752], fill=hexrgb("#5B3B2A"))
    draw.rounded_rectangle([60, 654, width - 60, 678], radius=9,
                           fill=hexrgb("#4D3225"), outline=cols["outline"], width=6)
    final_colour = cols["red"] if params.get("final_ring_colour", "red") == "red" else cols["amber"]
    badge_font = fonts.get("ui_bold", type_size(style, "number_badge_size", 42))
    for idx, (cx, land_t) in enumerate(zip(xs, land_times)):
        if t < land_t + 0.02:
            continue
        p = clamp((t - (land_t + 0.02)) / 0.18, 0.0, 1.0)
        rad = 34 + (1.0 - p) * 22
        is_final = idx == len(xs) - 1 and len(xs) >= 5
        if is_final:
            rad *= 1.0 + 0.42 * max(0.0, 1.0 - (t - land_t) / 0.85)
        col = final_colour if is_final else cols["amber"]
        cy = CUPS_RING_Y
        draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad],
                     fill=hexrgb("#11141D"), outline=col, width=6)
        if is_final and t - land_t < 0.65:
            rr = rad + 38 * clamp((t - land_t) / 0.65, 0.0, 1.0)
            pulse_fade = 1.0 - clamp((t - land_t) / 0.65, 0.0, 1.0)
            pulse_col = tuple(int(pulse_fade * c + (1.0 - pulse_fade) * 17) for c in final_colour)
            draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], outline=pulse_col, width=4)
        draw_number_badge(draw, cx, cy, idx + 1, rad, col, badge_font, cols["outline"],
                          fill=hexrgb("#11141D"), width=6)
    return image

