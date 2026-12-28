from __future__ import annotations

from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw

from .common import hexrgb, rgba


PORTRAIT_SOURCE_SIZE = (1080, 1920)
PORTRAIT_CROP = (0, 455, 1080, 1535)  # 1080x1080 at original 1:1 scale
PORTRAIT_PASTE_X = 420

PORTRAIT_CFG = {
    "aarav": {
        "skin": hexrgb("#B87955"), "shadow": hexrgb("#8E573F"), "hair": hexrgb("#111217"),
        "coat": hexrgb("#1D304A"), "coat_hi": hexrgb("#29415F"), "inner": hexrgb("#B7B4AA"),
        "brow": 0.0, "mouth": -5,
    },
    "mina": {
        "skin": hexrgb("#A96C4C"), "shadow": hexrgb("#7D4935"), "hair": hexrgb("#4B4747"),
        "coat": hexrgb("#C4BFB3"), "coat_hi": hexrgb("#D5D0C4"), "inner": hexrgb("#722F2F"),
        "brow": -7.0, "mouth": 0,
    },
    "kancha": {
        "skin": hexrgb("#8D5C3F"), "shadow": hexrgb("#613B29"), "hair": hexrgb("#5A5854"),
        "coat": hexrgb("#563722"), "coat_hi": hexrgb("#6E492F"), "inner": hexrgb("#30231D"),
        "brow": -8.0, "mouth": -2,
    },
    "pemba": {
        "skin": hexrgb("#B27B56"), "shadow": hexrgb("#83543A"), "hair": hexrgb("#101216"),
        "coat": hexrgb("#24483C"), "coat_hi": hexrgb("#315D4D"), "inner": hexrgb("#8A7A63"),
        "brow": -1.0, "mouth": 0,
    },
}

PORTRAIT_ALIASES = {
    "mina-mashi": "mina",
    "kancha-kaka": "kancha",
}


def _fill(color: tuple[int, int, int], alpha: int = 255) -> tuple[int, int, int, int]:
    return rgba(color, alpha)


def draw_character_eye(draw: ImageDraw.ImageDraw, cx: float, cy: float, cfg: dict[str, Any],
                       outline: tuple[int, int, int], half_lidded: bool = False,
                       wide: bool = False) -> None:
    ew = 68 if wide else 62
    eh = 37 if wide else 32
    draw.ellipse(
        [cx - ew // 2, cy - eh // 2, cx + ew // 2, cy + eh // 2],
        fill=_fill(hexrgb("#EEEBE3")), outline=_fill(outline), width=5,
    )
    if half_lidded:
        draw.pieslice(
            [cx - ew // 2 - 3, cy - eh // 2 - 8, cx + ew // 2 + 3, cy + eh // 2],
            190, 350, fill=_fill(cfg["skin"]), outline=_fill(outline), width=4,
        )
    pr = 10 if not wide else 9
    draw.ellipse([cx - pr, cy - pr + 2, cx + pr, cy + pr + 2], fill=_fill(hexrgb("#111116")))
    draw.ellipse([cx - pr + 3, cy - pr + 5, cx - pr + 7, cy - pr + 9], fill=_fill(hexrgb("#D8D8D2")))


@lru_cache(maxsize=8)
def _build_portrait_character_rgba(character_name: str, closeup: bool,
                                   red_key: tuple[int, int, int],
                                   amber_key: tuple[int, int, int],
                                   outline_key: tuple[int, int, int]) -> Image.Image:
    name = character_name
    cfg = PORTRAIT_CFG[name]
    width, height = PORTRAIT_SOURCE_SIZE
    outline = outline_key
    red = red_key
    amber = amber_key
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # Mina's cream veil sits behind the head.
    if name == "mina":
        draw.ellipse([248, 470, 832, 1260], fill=_fill(cfg["coat"]), outline=_fill(outline), width=11)
        draw.arc([286, 520, 794, 1210], 205, 335, fill=_fill(cfg["coat_hi"]), width=16)
        draw.ellipse([478, 462, 602, 586], fill=_fill(hexrgb("#999693")), outline=_fill(outline), width=8)
        draw.arc([492, 478, 588, 574], 200, 340, fill=_fill(hexrgb("#B4B1AD")), width=8)

    coat = cfg["coat"]
    coat_hi = cfg["coat_hi"]
    draw.polygon(
        [(60, height), (126, 1375), (260, 1190), (410, 1110), (470, 1068),
         (610, 1068), (670, 1110), (820, 1190), (954, 1375), (1020, height)],
        fill=_fill(coat), outline=_fill(outline), width=10,
    )
    draw.polygon(
        [(126, 1375), (260, 1190), (410, 1110), (470, 1068), (442, 1330),
         (378, height), (60, height)],
        fill=_fill(coat_hi),
    )
    draw.line([(126, 1375), (260, 1190), (410, 1110), (470, 1068)], fill=_fill(outline), width=10)

    if name == "aarav":
        draw.polygon([(438, 1080), (642, 1080), (588, 1510), (540, 1600), (492, 1510)],
                     fill=_fill(cfg["inner"]), outline=_fill(outline), width=7)
        draw.polygon([(438, 1080), (492, 1510), (330, 1920), (190, 1920)],
                     fill=_fill(coat), outline=_fill(outline), width=8)
        draw.polygon([(642, 1080), (588, 1510), (750, 1920), (890, 1920)],
                     fill=_fill(coat), outline=_fill(outline), width=8)
    elif name == "mina":
        draw.polygon([(402, 1088), (680, 1088), (862, 1920), (618, 1920)],
                     fill=_fill(cfg["inner"]), outline=_fill(outline), width=8)
        draw.line([(628, 1110), (792, 1920)], fill=_fill(hexrgb("#D7C9A9")), width=13)
        draw.line([(648, 1108), (814, 1920)], fill=_fill(outline), width=4)
        draw.line([(205, 1270), (285, 1920)], fill=_fill(cfg["inner"]), width=26)
        draw.line([(205, 1270), (285, 1920)], fill=_fill(outline), width=6)
    elif name == "kancha":
        draw.polygon([(360, 1100), (538, 1540), (470, 1920), (266, 1920)],
                     fill=_fill(coat_hi), outline=_fill(outline), width=8)
        draw.polygon([(720, 1100), (540, 1540), (612, 1920), (818, 1920)],
                     fill=_fill(hexrgb("#4A2F20")), outline=_fill(outline), width=8)
        draw.polygon([(450, 1080), (630, 1080), (580, 1380), (540, 1450), (500, 1380)],
                     fill=_fill(cfg["inner"]), outline=_fill(outline), width=6)
    else:
        draw.polygon([(430, 1080), (650, 1080), (592, 1320), (540, 1370), (488, 1320)],
                     fill=_fill(cfg["inner"]), outline=_fill(outline), width=7)
        draw.line([(540, 1365), (540, 1920)], fill=_fill(hexrgb("#10221D")), width=8)
        draw.line([(540, 1365), (540, 1920)], fill=_fill(hexrgb("#79A08E")), width=3)

    draw.rounded_rectangle([470, 930, 610, 1135], radius=28, fill=_fill(cfg["skin"]),
                           outline=_fill(outline), width=8)
    draw.polygon([(474, 936), (606, 936), (606, 1016), (540, 1050), (474, 1016)], fill=_fill(cfg["shadow"]))
    draw.line([(474, 936), (474, 1130)], fill=_fill(outline), width=8)
    draw.line([(606, 936), (606, 1130)], fill=_fill(outline), width=8)

    draw.ellipse([330, 725, 394, 840], fill=_fill(cfg["skin"]), outline=_fill(outline), width=8)
    draw.ellipse([686, 725, 750, 840], fill=_fill(cfg["skin"]), outline=_fill(outline), width=8)
    draw.arc([346, 750, 380, 815], 90, 270, fill=_fill(cfg["shadow"]), width=6)
    draw.arc([700, 750, 734, 815], 270, 90, fill=_fill(cfg["shadow"]), width=6)

    draw.ellipse([355, 516, 725, 992], fill=_fill(cfg["skin"]), outline=_fill(outline), width=11)
    draw.polygon(
        [(560, 548), (650, 584), (704, 682), (700, 816), (654, 920),
         (576, 974), (540, 980), (540, 860), (566, 750), (548, 626)],
        fill=_fill(cfg["shadow"]),
    )
    draw.ellipse([355, 516, 725, 992], outline=_fill(outline), width=11)

    if name == "aarav":
        draw.polygon([(362, 714), (370, 608), (430, 540), (600, 518), (690, 572),
                      (718, 690), (682, 636), (594, 602), (466, 610), (400, 658)],
                     fill=_fill(cfg["hair"]), outline=_fill(outline), width=8)
        draw.line([(400, 590), (510, 545), (620, 552)], fill=_fill(hexrgb("#272A32")), width=10)
    elif name == "mina":
        draw.polygon([(360, 726), (366, 610), (432, 534), (600, 518), (684, 568),
                      (716, 720), (674, 646), (586, 612), (468, 618), (404, 666)],
                     fill=_fill(cfg["hair"]), outline=_fill(outline), width=8)
        draw.polygon([(376, 650), (408, 570), (448, 612), (420, 640)], fill=_fill(hexrgb("#A6A3A0")))
        draw.polygon([(660, 566), (696, 638), (672, 668), (634, 616)], fill=_fill(hexrgb("#A6A3A0")))
    elif name == "kancha":
        draw.polygon([(358, 708), (368, 606), (430, 530), (612, 520), (688, 574),
                      (714, 698), (674, 628), (590, 598), (464, 606), (398, 650)],
                     fill=_fill(cfg["hair"]), outline=_fill(outline), width=8)
        draw.arc([394, 548, 676, 730], 205, 335, fill=_fill(hexrgb("#85827D")), width=10)
    else:
        draw.polygon([(358, 696), (372, 594), (438, 522), (616, 516), (692, 574),
                      (716, 694), (670, 622), (584, 592), (456, 602), (392, 650)],
                     fill=_fill(cfg["hair"]), outline=_fill(outline), width=8)
        draw.arc([404, 544, 664, 700], 210, 330, fill=_fill(hexrgb("#2B2E38")), width=10)

    brow = cfg["brow"]
    draw.line([(414, 704), (498, 690 + brow)], fill=_fill(hexrgb("#201817")), width=13)
    draw.line([(582, 690 + brow), (666, 704)], fill=_fill(hexrgb("#201817")), width=13)
    draw.line([(414, 704), (498, 690 + brow)], fill=_fill(cfg["hair"]), width=5)
    draw.line([(582, 690 + brow), (666, 704)], fill=_fill(cfg["hair"]), width=5)

    half = name in ("mina", "kancha")
    wide = name in ("aarav", "pemba")
    draw_character_eye(draw, 462, 758, cfg, outline, half_lidded=half, wide=wide)
    draw_character_eye(draw, 618, 758, cfg, outline, half_lidded=half, wide=wide)

    if half:
        draw.arc([424, 774, 500, 814], 15, 165, fill=_fill(cfg["shadow"]), width=5)
        draw.arc([580, 774, 656, 814], 15, 165, fill=_fill(cfg["shadow"]), width=5)

    draw.line([(540, 758), (532, 842)], fill=_fill(outline), width=7)
    draw.line([(532, 842), (558, 848)], fill=_fill(outline), width=7)
    draw.line([(558, 848), (570, 836)], fill=_fill(cfg["shadow"]), width=6)

    mouth_y = 908
    if cfg["mouth"] < 0:
        draw.arc([484, mouth_y - 22, 596, mouth_y + 18], 15, 165, fill=_fill(hexrgb("#4A2420")), width=8)
    elif cfg["mouth"] > 0:
        draw.arc([484, mouth_y - 20, 596, mouth_y + 20], 195, 345, fill=_fill(hexrgb("#4A2420")), width=8)
    else:
        draw.line([(490, mouth_y), (590, mouth_y)], fill=_fill(hexrgb("#4A2420")), width=8)

    if name == "mina":
        draw.ellipse([531, 674, 549, 692], fill=_fill(red), outline=_fill(outline), width=3)
        draw.ellipse([566, 822, 580, 836], fill=_fill(amber), outline=_fill(outline), width=3)
        draw.ellipse([336, 802, 366, 836], outline=_fill(amber), width=6)
        draw.ellipse([714, 802, 744, 836], outline=_fill(amber), width=6)
        for y in (648, 668):
            draw.arc([446, y - 10, 634, y + 18], 200, 340, fill=_fill(cfg["shadow"]), width=4)
        draw.line([(490, 872), (476, 908)], fill=_fill(cfg["shadow"]), width=4)
        draw.line([(590, 872), (604, 908)], fill=_fill(cfg["shadow"]), width=4)
    elif name == "kancha":
        draw.rounded_rectangle([482, 876, 538, 897], radius=10, fill=_fill(hexrgb("#777570")),
                               outline=_fill(outline), width=4)
        draw.rounded_rectangle([542, 876, 598, 897], radius=10, fill=_fill(hexrgb("#777570")),
                               outline=_fill(outline), width=4)
        for y in (644, 665, 686):
            draw.arc([446, y - 8, 634, y + 16], 205, 335, fill=_fill(cfg["shadow"]), width=4)
        draw.line([(416, 760), (400, 746)], fill=_fill(cfg["shadow"]), width=4)
        draw.line([(416, 768), (396, 770)], fill=_fill(cfg["shadow"]), width=4)
        draw.line([(664, 760), (680, 746)], fill=_fill(cfg["shadow"]), width=4)
        draw.line([(664, 768), (684, 770)], fill=_fill(cfg["shadow"]), width=4)
        draw.line([(488, 866), (474, 914)], fill=_fill(cfg["shadow"]), width=5)
        draw.line([(592, 866), (606, 914)], fill=_fill(cfg["shadow"]), width=5)
    elif name == "aarav":
        draw.line([(508, 882), (478, 902)], fill=_fill(cfg["shadow"]), width=4)
        draw.line([(572, 882), (602, 902)], fill=_fill(cfg["shadow"]), width=4)
        draw.arc([432, 650, 648, 704], 205, 335, fill=_fill(cfg["shadow"]), width=4)
    else:
        draw.ellipse([530, 676, 550, 696], fill=_fill(hexrgb("#6E3B2B")))
        draw.line([(530, 920), (486, 942)], fill=_fill(cfg["shadow"]), width=6)
        draw.line([(550, 920), (594, 942)], fill=_fill(cfg["shadow"]), width=6)

    return image


def portrait_character_layer(character_name: str, closeup: bool,
                             palette_cols: dict[str, tuple[int, int, int]]) -> Image.Image:
    canonical = PORTRAIT_ALIASES.get(character_name, character_name)
    if canonical not in PORTRAIT_CFG:
        raise KeyError(f"No approved portrait art for character '{character_name}'")
    layer = _build_portrait_character_rgba(
        canonical,
        bool(closeup),
        palette_cols.get("red", hexrgb("#D83A32")),
        palette_cols.get("amber", hexrgb("#E2A23D")),
        palette_cols.get("outline", hexrgb("#090A0E")),
    )
    return layer.crop(PORTRAIT_CROP)

