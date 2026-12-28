from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw

from .common import (
    FontBook,
    canvas_size,
    composite_layer,
    draw_fog_layer,
    draw_number_badge,
    draw_pine,
    glow_circle,
    glow_rect,
    hexrgb,
    palette,
    rgba,
    sky_base,
    type_size,
)
from .portrait_art import PORTRAIT_PASTE_X, portrait_character_layer


def build_bungalow_background(style: dict[str, Any], params: dict[str, Any] | None = None) -> Image.Image:
    params = params or {}
    width, height = canvas_size(style)
    cols = palette(style)
    outline = cols["outline"]
    image = sky_base(style, horizon=700, moon=(380, 190, 88))
    draw = ImageDraw.Draw(image)

    for x, base_y, h, w, col in [
        (74, 812, 430, 200, hexrgb("#0A1417")),
        (178, 825, 330, 160, hexrgb("#0D1B1E")),
        (1742, 825, 340, 165, hexrgb("#0D1B1E")),
        (1846, 816, 455, 215, hexrgb("#091316")),
    ]:
        draw_pine(draw, x, base_y, h, w, col)

    draw.polygon(
        [(0, 818), (320, 764), (720, 790), (1050, 754), (1430, 790),
         (1680, 768), (width, 792), (width, height), (0, height)],
        fill=hexrgb("#0A1117"),
    )

    wood = hexrgb("#2B211C")
    wood_dark = hexrgb("#1A1514")
    draw.rectangle([704, 654, 738, 820], fill=wood, outline=outline, width=6)
    draw.rectangle([1182, 654, 1216, 820], fill=wood, outline=outline, width=6)
    draw.line([(720, 700), (1200, 800)], fill=wood_dark, width=13)
    draw.line([(1200, 700), (720, 800)], fill=wood_dark, width=13)
    draw.rectangle([686, 800, 1234, 826], fill=wood_dark, outline=outline, width=6)

    draw.polygon([(588, 360), (960, 244), (1332, 360)], fill=hexrgb("#181D24"), outline=outline, width=9)
    draw.polygon([(748, 350), (960, 278), (1172, 350)], fill=hexrgb("#222930"), outline=outline, width=6)
    draw.rectangle([648, 354, 1272, 660], fill=hexrgb("#34332F"), outline=outline, width=9)
    for y in range(394, 646, 42):
        draw.line([(651, y), (1269, y)], fill=hexrgb("#272724"), width=3)
    draw.rectangle([568, 338, 1352, 378], fill=hexrgb("#39281F"), outline=outline, width=8)
    draw.rectangle([600, 376, 630, 742], fill=hexrgb("#35261F"), outline=outline, width=7)
    draw.rectangle([1290, 376, 1320, 742], fill=hexrgb("#35261F"), outline=outline, width=7)
    draw.rectangle([594, 650, 1326, 698], fill=hexrgb("#3B2920"), outline=outline, width=8)

    draw.rectangle([612, 620, 1310, 648], fill=hexrgb("#4A3327"), outline=outline, width=5)
    for x in range(676, 1300, 72):
        draw.line([(x, 646), (x, 656)], fill=hexrgb("#2A1C17"), width=5)

    window_box = (764, 416, 1156, 636)

    def _window_glow(layer: ImageDraw.ImageDraw) -> None:
        glow_rect(layer, window_box, 14, cols["amber"], max_alpha=88, steps=7, grow_px=20)

    image = composite_layer(image, _window_glow)
    draw = ImageDraw.Draw(image)
    draw.rectangle([758, 410, 1162, 642], fill=hexrgb("#2A1B15"), outline=outline, width=10)
    draw.rectangle([772, 424, 1148, 628], fill=hexrgb("#D9953F"))
    draw.rectangle([784, 436, 1136, 616], fill=hexrgb("#E8AA4C"))

    figure_count = int(params.get("window_figures", 4))
    centers = [830, 924, 1018, 1112]
    for idx, x in enumerate(centers[: max(0, min(4, figure_count))]):
        head_r = 25 if idx in (0, 3) else 27
        head_y = 520 if idx != 2 else 514
        draw.ellipse([x - head_r, head_y - head_r, x + head_r, head_y + head_r], fill=hexrgb("#17130F"))
        draw.rounded_rectangle([x - 34, head_y + 18, x + 34, 622], radius=18, fill=hexrgb("#17130F"))
    for x in [870, 972, 1074]:
        draw.rectangle([x - 7, 420, x + 7, 630], fill=hexrgb("#2A1B15"), outline=outline, width=2)
    draw.rectangle([768, 510, 1152, 522], fill=hexrgb("#2A1B15"))
    draw.rectangle([758, 410, 1162, 642], outline=outline, width=9)
    draw.rectangle([788, 660, 1136, 686], fill=hexrgb("#2A1D18"), outline=outline, width=5)

    draw.rectangle([1202, 268, 1244, 356], fill=hexrgb("#1B1D20"), outline=outline, width=6)
    draw.rectangle([1222, 254, 1258, 284], fill=hexrgb("#272A2E"), outline=outline, width=5)

    image = draw_fog_layer(image, 786, alpha=46, phase=0.0, height=182)
    image = draw_fog_layer(image, 886, alpha=30, phase=1.6, height=174)
    return image


def draw_portrait_background(style: dict[str, Any], closeup: bool = False) -> Image.Image:
    width, height = canvas_size(style)
    cols = palette(style)
    outline = cols["outline"]
    image = Image.new("RGB", (width, height), cols["night"])
    draw = ImageDraw.Draw(image)
    for y in range(height):
        f = y / max(1, height)
        col = tuple(int(a + (b - a) * (0.35 + 0.35 * f)) for a, b in zip(hexrgb("#080B12"), hexrgb("#111B2A")))
        draw.line([(0, y), (width, y)], fill=col)

    draw.rectangle([148, 112, 430, 666], fill=hexrgb("#111D2E"), outline=outline, width=9)
    for x in [240, 338]:
        draw.rectangle([x - 5, 116, x + 5, 662], fill=hexrgb("#0B0E14"))
    for y in [296, 476]:
        draw.rectangle([152, y - 5, 426, y + 5], fill=hexrgb("#0B0E14"))
    draw.rectangle([1498, 96, 1786, 742], fill=hexrgb("#1C1515"), outline=outline, width=8)
    for x in [1564, 1642, 1720]:
        draw.line([(x, 104), (x, 734)], fill=hexrgb("#100D0F"), width=4)

    glow_col = cols["amber"] if closeup else hexrgb("#C68C43")
    glow_max = 80 if closeup else 52

    def _back_glow(layer: ImageDraw.ImageDraw) -> None:
        glow_circle(layer, 690 if closeup else 640, 760, 660, glow_col, max_alpha=glow_max, steps=7)
        glow_circle(layer, 1480, 350, 440, hexrgb("#506C8C"), max_alpha=24, steps=6)
        if closeup:
            glow_circle(layer, 960, 890, 360, cols["gold"], max_alpha=58, steps=6)

    return composite_layer(image, _back_glow)


def render_portrait_scene(style: dict[str, Any], character: str, closeup: bool = False) -> Image.Image:
    base = draw_portrait_background(style, closeup).convert("RGBA")
    layer = portrait_character_layer(character, closeup, palette(style))
    base.alpha_composite(layer, (PORTRAIT_PASTE_X, 0))
    return base.convert("RGB")


def build_four_figures_background(style: dict[str, Any], fonts: FontBook | None = None,
                                  params: dict[str, Any] | None = None) -> Image.Image:
    width, height = canvas_size(style)
    cols = palette(style)
    outline = cols["outline"]
    image = sky_base(style, horizon=760, moon=(330, 180, 82))
    image = draw_fog_layer(image, 690, alpha=48, phase=0.4, height=210)
    draw = ImageDraw.Draw(image)
    for x, base_y, h, w, col in [
        (92, 806, 390, 180, hexrgb("#091316")),
        (180, 820, 285, 145, hexrgb("#0D1B1E")),
        (1738, 820, 300, 150, hexrgb("#0D1B1E")),
        (1832, 812, 410, 190, hexrgb("#091316")),
    ]:
        draw_pine(draw, x, base_y, h, w, col)

    draw.polygon(
        [(0, 800), (360, 770), (760, 792), (1120, 766), (1510, 790),
         (width, 772), (width, height), (0, height)],
        fill=hexrgb("#0B1118"),
    )

    figures = [
        ("aarav", 444, 468, hexrgb("#1B2C45"), hexrgb("#A66A47"), hexrgb("#111216")),
        ("mina", 792, 440, hexrgb("#BDB4A5"), hexrgb("#9D6245"), hexrgb("#4A4545")),
        ("kancha", 1140, 428, hexrgb("#553724"), hexrgb("#87583D"), hexrgb("#5B5752")),
        ("pemba", 1486, 452, hexrgb("#22483D"), hexrgb("#A9704D"), hexrgb("#101216")),
    ]
    scale = 1.03
    foot_y = 884
    badge_font = fonts.get("ui_bold", type_size(style, "number_badge_size", 42)) if fonts else None
    for idx, (name, cx, height_px, coat, skin, hair) in enumerate(figures):
        head_r = 39 * scale
        fig_h = height_px * scale
        head_y = foot_y - fig_h + 48 * scale
        body_top = head_y + head_r * 0.72
        body_bottom = foot_y - 72 * scale
        shoulder = 76 * scale if name not in ("mina", "kancha") else 70 * scale

        draw.polygon(
            [(cx - 42 * scale, body_bottom - 25 * scale), (cx - 5 * scale, body_bottom - 25 * scale),
             (cx - 14 * scale, foot_y), (cx - 52 * scale, foot_y)],
            fill=hexrgb("#15171C"), outline=outline, width=5,
        )
        draw.polygon(
            [(cx + 5 * scale, body_bottom - 25 * scale), (cx + 42 * scale, body_bottom - 25 * scale),
             (cx + 52 * scale, foot_y), (cx + 14 * scale, foot_y)],
            fill=hexrgb("#15171C"), outline=outline, width=5,
        )
        draw.polygon(
            [(cx - shoulder + 6, body_top + 30 * scale),
             (cx - shoulder - 22 * scale, body_bottom - 35 * scale),
             (cx - shoulder + 3, body_bottom - 15 * scale),
             (cx - 38 * scale, body_top + 42 * scale)],
            fill=coat, outline=outline, width=6,
        )
        draw.polygon(
            [(cx + shoulder - 6, body_top + 30 * scale),
             (cx + shoulder + 22 * scale, body_bottom - 35 * scale),
             (cx + shoulder - 3, body_bottom - 15 * scale),
             (cx + 38 * scale, body_top + 42 * scale)],
            fill=coat, outline=outline, width=6,
        )
        draw.polygon(
            [(cx - shoulder, body_top + 20 * scale), (cx - 38 * scale, body_top),
             (cx + 38 * scale, body_top), (cx + shoulder, body_top + 20 * scale),
             (cx + 58 * scale, body_bottom), (cx - 58 * scale, body_bottom)],
            fill=coat, outline=outline, width=7,
        )
        draw.rectangle([cx - 25 * scale, head_y + head_r - 8 * scale,
                        cx + 25 * scale, body_top + 20 * scale],
                       fill=skin, outline=outline, width=5)
        draw.ellipse([cx - head_r, head_y - head_r, cx + head_r, head_y + head_r],
                     fill=skin, outline=outline, width=7)
        draw.chord([cx - head_r - 4, head_y - head_r - 9,
                    cx + head_r + 4, head_y + head_r - 5],
                   185, 355, fill=hair, outline=outline, width=5)
        if name == "mina":
            draw.ellipse([cx - 16 * scale, head_y - head_r - 26 * scale,
                          cx + 16 * scale, head_y - head_r + 6 * scale],
                         fill=hexrgb("#999693"), outline=outline, width=5)
        for ex in (cx - 14 * scale, cx + 14 * scale):
            draw.ellipse([ex - 3 * scale, head_y - 4 * scale,
                          ex + 3 * scale, head_y + 4 * scale], fill=hexrgb("#151418"))
        if name == "mina":
            draw.ellipse([cx - 5 * scale, head_y - 25 * scale,
                          cx + 5 * scale, head_y - 15 * scale], fill=cols["red"])
        ring_y = head_y - 92 * scale
        if badge_font is not None:
            draw_number_badge(draw, cx, ring_y, idx + 1, 31, cols["amber"], badge_font, outline)
        else:
            draw.ellipse([cx - 31, ring_y - 31, cx + 31, ring_y + 31],
                         fill=hexrgb("#11141D"), outline=cols["amber"], width=5)

    image = draw_fog_layer(image, 790, alpha=56, phase=1.8, height=180)
    image = draw_fog_layer(image, 882, alpha=34, phase=2.9, height=170)
    return image

