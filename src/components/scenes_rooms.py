from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw

from .common import (
    FontBook,
    canvas_size,
    composite_layer,
    draw_fog_layer,
    draw_number_badge,
    glow_rect,
    hexrgb,
    palette,
    rgba,
    type_size,
)


def _draw_bed(draw: ImageDraw.ImageDraw, idx: int, x: float, y: float, scale: float,
              blanket: tuple[int, int, int], skin: tuple[int, int, int], hair: tuple[int, int, int],
              cols: dict[str, tuple[int, int, int]], badge_font) -> None:
    outline = cols["outline"]
    s = scale
    bw, bh = 440 * s, 420 * s
    draw.rounded_rectangle([x + 14 * s, y + 18 * s, x + bw + 14 * s, y + bh + 18 * s],
                           radius=26 * s, fill=hexrgb("#0B0809"))
    draw.rounded_rectangle([x, y, x + bw, y + bh], radius=26 * s,
                           fill=hexrgb("#442F25"), outline=outline, width=8)
    draw.rounded_rectangle([x + 18 * s, y + 18 * s, x + bw - 18 * s, y + bh - 18 * s],
                           radius=20 * s, fill=hexrgb("#75665B"), outline=outline, width=5)
    draw.rounded_rectangle([x + 48 * s, y + 34 * s, x + bw - 48 * s, y + 122 * s],
                           radius=24 * s, fill=hexrgb("#C1BCAF"), outline=outline, width=5)
    hx, hy = x + bw / 2, y + 84 * s
    draw.ellipse([hx - 42 * s, hy - 42 * s, hx + 42 * s, hy + 42 * s],
                 fill=skin, outline=outline, width=6)
    draw.chord([hx - 45 * s, hy - 52 * s, hx + 45 * s, hy + 24 * s],
               185, 355, fill=hair, outline=outline, width=5)
    draw.arc([hx - 24 * s, hy - 5 * s, hx - 4 * s, hy + 9 * s],
             15, 165, fill=hexrgb("#35211A"), width=4)
    draw.arc([hx + 4 * s, hy - 5 * s, hx + 24 * s, hy + 9 * s],
             15, 165, fill=hexrgb("#35211A"), width=4)
    draw.line([(hx - 10 * s, hy + 22 * s), (hx + 10 * s, hy + 22 * s)],
              fill=hexrgb("#5A3026"), width=4)
    draw.rounded_rectangle([x + 28 * s, y + 132 * s, x + bw - 28 * s, y + bh - 28 * s],
                           radius=34 * s, fill=blanket, outline=outline, width=6)
    draw.arc([x + 74 * s, y + 146 * s, x + bw - 74 * s, y + 258 * s], 195, 345,
             fill=tuple(min(255, c + 24) for c in blanket), width=10)
    draw.line([(x + 72 * s, y + 300 * s), (x + bw - 72 * s, y + 300 * s)],
              fill=tuple(max(0, c - 26) for c in blanket), width=7)
    for sx in range(int(x + 76 * s), int(x + bw - 60 * s), max(1, int(58 * s))):
        draw.line([(sx, y + bh - 54 * s), (sx, y + bh - 28 * s)],
                  fill=hexrgb("#2A1C17"), width=5)
    bx, by = x + bw - 54 * s, y + bh - 54 * s
    draw_number_badge(draw, bx, by, idx + 1, 30, cols["amber"], badge_font, outline)


def build_four_beds_background(style: dict[str, Any], fonts: FontBook | None = None,
                               params: dict[str, Any] | None = None) -> Image.Image:
    width, height = canvas_size(style)
    cols = palette(style)
    image = Image.new("RGB", (width, height), hexrgb("#1B1214"))
    draw = ImageDraw.Draw(image)
    for y in range(0, height, 72):
        shade = 0.95 + 0.05 * math.sin(y * 0.041)
        col = tuple(int(v * shade) for v in hexrgb("#211517"))
        draw.rectangle([0, y, width, y + 72], fill=col)
        draw.line([(0, y), (width, y)], fill=hexrgb("#130D0F"), width=4)
    for row, y in enumerate(range(0, height, 72)):
        for x in range(-90 if row % 2 else 10, width, 300):
            draw.line([(x, y), (x, y + 72)], fill=hexrgb("#160F11"), width=3)

    beds = [
        (518, 66, hexrgb("#213A58"), hexrgb("#B87955"), hexrgb("#111217")),
        (1042, 66, hexrgb("#643034"), hexrgb("#A96C4C"), hexrgb("#8D8A86")),
        (518, 470, hexrgb("#573A27"), hexrgb("#8D5C3F"), hexrgb("#777570")),
        (1042, 470, hexrgb("#274C40"), hexrgb("#B27B56"), hexrgb("#111217")),
    ]
    badge_font = fonts.get("ui_bold", type_size(style, "number_badge_size", 42)) if fonts else None
    for idx, (x, y, blanket, skin, hair) in enumerate(beds):
        if badge_font is not None:
            _draw_bed(draw, idx, x, y, 0.82, blanket, skin, hair, cols, badge_font)
    image = draw_fog_layer(image, 838, alpha=18, phase=0.2, height=170)
    return image


def build_chappals_background(style: dict[str, Any], fonts: FontBook | None = None,
                              params: dict[str, Any] | None = None) -> Image.Image:
    width, height = canvas_size(style)
    cols = palette(style)
    outline = cols["outline"]
    image = Image.new("RGB", (width, height), hexrgb("#191214"))
    draw = ImageDraw.Draw(image)
    for y in range(0, 600, 48):
        draw.rectangle([0, y, width, y + 48], fill=hexrgb("#201614"))
        draw.line([(0, y), (width, y)], fill=hexrgb("#120D0E"), width=4)
    for x in range(120, width, 210):
        draw.line([(x, 0), (x, 600)], fill=hexrgb("#160F10"), width=3)

    draw.rectangle([760, 74, 1160, 600], fill=hexrgb("#2B1C18"), outline=outline, width=12)
    for x in [852, 956, 1060]:
        draw.line([(x, 86), (x, 588)], fill=hexrgb("#140E0F"), width=5)
    draw.line([(776, 326), (1144, 326)], fill=hexrgb("#140E0F"), width=7)
    draw.ellipse([1090, 376, 1118, 404], fill=cols["amber"], outline=outline, width=4)

    def _door_glow(layer: ImageDraw.ImageDraw) -> None:
        glow_rect(layer, (778, 578, 1142, 612), 12, cols["amber"],
                  max_alpha=92, steps=6, grow_px=16)
        layer.polygon([(760, 600), (1160, 600), (1580, 920), (340, 920)],
                      fill=rgba(cols["amber"], 22))

    image = composite_layer(image, _door_glow)
    draw = ImageDraw.Draw(image)
    draw.polygon([(0, 600), (width, 600), (width, height), (0, height)], fill=hexrgb("#211819"))
    for y in range(612, height, 62):
        draw.line([(0, y), (width, y)], fill=hexrgb("#171011"), width=4)
    for bottom_x in [-240, 120, 480, 840, 1200, 1560, 2160]:
        draw.line([(960 + (bottom_x - 960) * 0.42, 600), (bottom_x, height)],
                  fill=hexrgb("#150F10"), width=4)

    pairs = [
        (386, hexrgb("#6D4A33"), hexrgb("#2A1A15")),
        (764, hexrgb("#B8B0A2"), hexrgb("#4B4039")),
        (1156, hexrgb("#4D4B4C"), hexrgb("#1C1B1F")),
        (1534, hexrgb("#385B4D"), hexrgb("#183029")),
    ]
    badge_font = fonts.get("ui_bold", type_size(style, "number_badge_size", 42)) if fonts else None
    sole_y = 646
    for idx, (cx, sole_col, strap_col) in enumerate(pairs):
        ring_y = 552
        if badge_font is not None:
            draw_number_badge(draw, cx, ring_y, idx + 1, 31, cols["amber"], badge_font, outline)
        for side, sx in enumerate([cx - 46, cx + 46]):
            draw.ellipse([sx - 42, sole_y + 142, sx + 42, sole_y + 180], fill=hexrgb("#0C090A"))
            draw.rounded_rectangle([sx - 35, sole_y + side * 10, sx + 35, sole_y + 160 + side * 10],
                                   radius=33, fill=sole_col, outline=outline, width=7)
            draw.rounded_rectangle([sx - 23, sole_y + 20 + side * 10, sx + 23, sole_y + 142 + side * 10],
                                   radius=22, fill=tuple(min(255, c + 16) for c in sole_col),
                                   outline=hexrgb("#1A1210"), width=4)
            draw.line([(sx - 27, sole_y + 58 + side * 10), (sx, sole_y + 92 + side * 10),
                       (sx + 27, sole_y + 58 + side * 10)], fill=strap_col, width=12, joint="curve")
            draw.line([(sx - 27, sole_y + 58 + side * 10), (sx, sole_y + 92 + side * 10),
                       (sx + 27, sole_y + 58 + side * 10)], fill=outline, width=3, joint="curve")
            draw.arc([sx - 22, sole_y + 108 + side * 10, sx + 22, sole_y + 154 + side * 10],
                     205, 335, fill=hexrgb("#201613"), width=5)
    image = draw_fog_layer(image, 850, alpha=24, phase=1.3, height=180)
    return image

