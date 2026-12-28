from __future__ import annotations

import math
import re
from typing import Any

from PIL import Image, ImageDraw

from .common import FontBook, canvas_size, clamp, ease, lerp, palette, rgba, type_size


def spoken_weight(word: str) -> float:
    clean = re.sub(r"[^a-z]", "", word.lower())
    syllables = max(1, len(re.findall(r"[aeiouy]+", clean)))
    return syllables + 0.6


def _word_colour(word: dict[str, Any], style: dict[str, Any],
                 cols: dict[str, tuple[int, int, int]]) -> tuple[int, int, int]:
    if word.get("colour") in cols:
        return cols[word["colour"]]
    role = word.get("role", "neutral")
    name = style.get("captions", {}).get("colours", {}).get(role, "white")
    return cols.get(name, cols.get("white", (247, 244, 238)))


def _chunks_have_timing(chunks: list[list[dict[str, Any]]]) -> bool:
    words = [word for chunk in chunks for word in chunk]
    return bool(words) and all(isinstance(word.get("start"), (int, float)) for word in words)


def build_caption_events(captions: list[dict[str, Any]], style: dict[str, Any],
                         fonts: FontBook) -> list[dict[str, Any]]:
    size = int(style.get("captions", {}).get("font_size", 58))
    normal_font = fonts.get(style.get("captions", {}).get("font", "caption"), size)
    bold_font = fonts.get(style.get("captions", {}).get("bold_font", "caption_bold"), size)
    cols = palette(style)
    events: list[dict[str, Any]] = []
    for phrase in captions:
        chunks = phrase.get("chunks", [])
        if not chunks:
            continue
        if _chunks_have_timing(chunks):
            for chunk in chunks:
                chunk_start = float(chunk[0]["start"])
                chunk_end = float(chunk[-1].get("chunk_end", chunk[-1].get("end", chunk_start + 0.3)))
                words = []
                for word in chunk:
                    role = word.get("role", "neutral")
                    bold = bool(word.get("bold", role != "neutral"))
                    words.append({
                        "text": str(word.get("text", "")),
                        "color": _word_colour(word, style, cols),
                        "font": bold_font if bold else normal_font,
                        "start": float(word.get("start", chunk_start)),
                    })
                events.append({"start": chunk_start, "end": chunk_end, "words": words})
        else:
            phrase_start = float(phrase.get("start", 0.0))
            phrase_end = float(phrase.get("end", phrase_start + 0.5))
            chunk_weights = [sum(spoken_weight(str(w.get("text", ""))) for w in chunk) for chunk in chunks]
            total_chunk_weight = sum(chunk_weights) or 1.0
            chunk_start = phrase_start
            for chunk_idx, (chunk, chunk_weight) in enumerate(zip(chunks, chunk_weights)):
                if chunk_idx == len(chunks) - 1:
                    chunk_end = phrase_end
                else:
                    chunk_end = chunk_start + (phrase_end - phrase_start) * (chunk_weight / total_chunk_weight)
                word_weights = [spoken_weight(str(w.get("text", ""))) for w in chunk]
                total_word_weight = sum(word_weights) or 1.0
                reveal_span = max(0.0, (chunk_end - chunk_start) * 0.82)
                consumed = 0.0
                words = []
                for word, weight in zip(chunk, word_weights):
                    role = word.get("role", "neutral")
                    bold = bool(word.get("bold", role != "neutral"))
                    words.append({
                        "text": str(word.get("text", "")),
                        "color": _word_colour(word, style, cols),
                        "font": bold_font if bold else normal_font,
                        "start": chunk_start + reveal_span * (consumed / total_word_weight),
                    })
                    consumed += weight
                events.append({"start": chunk_start, "end": chunk_end, "words": words})
                chunk_start = chunk_end
    return events


def draw_caption_event(draw: ImageDraw.ImageDraw, event: dict[str, Any], t: float,
                       style: dict[str, Any], width: int) -> None:
    captions = style.get("captions", {})
    anim = captions.get("animation", {})
    shadow = captions.get("shadow", {})
    size = int(captions.get("font_size", 58))
    y_top = int(style.get("layout", {}).get("caption_y_top", 918))
    stroke = int(captions.get("stroke_width", 8))
    space_font = event["words"][0]["font"]
    space_w = draw.textlength(" ", font=space_font)
    word_items = []
    for word in event["words"]:
        word_items.append({
            "text": word["text"],
            "color": word["color"],
            "font": word["font"],
            "width": draw.textlength(word["text"], font=word["font"]),
            "start": float(word["start"]),
        })
    if not word_items:
        return
    count = len(word_items)
    full_w = sum(item["width"] for item in word_items) + space_w * (count - 1)
    visible_count = sum(1 for item in word_items if t >= item["start"])
    if visible_count == 0:
        return

    def span_width(k: int) -> float:
        return sum(item["width"] for item in word_items[:k]) + space_w * (k - 1)

    def centred_offset(k: int) -> float:
        return (full_w - span_width(k)) / 2.0

    latest_idx = visible_count - 1
    if visible_count == 1:
        offset = centred_offset(1)
    else:
        recenter_s = max(0.001, float(anim.get("recenter_s", 0.085)))
        shift = ease(clamp((t - word_items[latest_idx]["start"]) / recenter_s, 0.0, 1.0))
        offset = lerp(centred_offset(visible_count - 1), centred_offset(visible_count), shift)

    chunk_reveal = max(0.001, float(anim.get("chunk_reveal_s", 0.12)))
    chunk_in = ease(clamp((t - event["start"]) / chunk_reveal, 0.0, 1.0))
    chunk_dy = round((1.0 - chunk_in) * float(anim.get("chunk_rise_px", 11)))
    full_left = width / 2.0 - full_w / 2.0 + offset
    x_cursor = full_left
    word_reveal = max(0.001, float(anim.get("word_reveal_s", 0.10)))
    word_alpha_s = max(0.001, float(anim.get("word_alpha_s", 0.055)))
    word_rise = float(anim.get("word_rise_px", 10))
    shadow_dx = int(shadow.get("dx", 5))
    shadow_dy = int(shadow.get("dy", 6))
    shadow_alpha = int(shadow.get("alpha", 195))
    for idx, item in enumerate(word_items):
        if idx < visible_count:
            word_age = t - item["start"]
            word_in = ease(clamp(word_age / word_reveal, 0.0, 1.0))
            word_alpha = int(255 * clamp(word_age / word_alpha_s, 0.0, 1.0))
            word_dy = round((1.0 - word_in) * word_rise)
            x = x_cursor
            y = y_top + chunk_dy + word_dy
            draw.text(
                (x + shadow_dx, y + shadow_dy), item["text"], font=item["font"],
                fill=rgba((0, 0, 0), int(shadow_alpha * word_alpha / 255)),
                stroke_width=stroke,
                stroke_fill=rgba((0, 0, 0), int(shadow_alpha * word_alpha / 255)),
            )
            draw.text(
                (x, y), item["text"], font=item["font"],
                fill=rgba(item["color"], word_alpha),
                stroke_width=stroke,
                stroke_fill=rgba(palette(style)["outline"], word_alpha),
            )
        x_cursor += item["width"] + space_w


def draw_title_overlay(draw: ImageDraw.ImageDraw, overlay: dict[str, Any], t: float,
                       style: dict[str, Any], fonts: FontBook) -> None:
    start, end = float(overlay.get("start", 0.0)), float(overlay.get("end", 3.0))
    if not (start <= t <= end):
        return
    fade_s = max(0.001, float(overlay.get("fade_s", 0.35)))
    alpha = min(1.0, (t - start) / fade_s, (end - t) / fade_s)
    if alpha <= 0.005:
        return
    width, _ = canvas_size(style)
    cols = palette(style)
    a = int(255 * alpha)
    layout = style.get("layout", {})
    top_y = int(layout.get("title_y", 54))
    rule_y = int(overlay.get("rule_y", layout.get("rule_y", 248)))
    small = str(overlay.get("eyebrow", ""))
    if small:
        small_font = fonts.get("condensed", type_size(style, "title_small_size", 30))
        sb = draw.textbbox((0, 0), small, font=small_font)
        draw.text(((width - (sb[2] - sb[0])) / 2, top_y), small, font=small_font,
                  fill=rgba(cols["amber"], a), stroke_width=2, stroke_fill=rgba(cols["outline"], a))
    title = str(overlay.get("title", ""))
    if title:
        deva = fonts.get("devanagari", type_size(style, "title_devanagari_size", 118), index=0)
        tb = draw.textbbox((0, 0), title, font=deva, stroke_width=7)
        tx = (width - (tb[2] - tb[0])) / 2
        ty = top_y + 46
        draw.text((tx + 4, ty + 7), title, font=deva,
                  fill=rgba((0, 0, 0), int(185 * alpha)),
                  stroke_width=9, stroke_fill=rgba((0, 0, 0), int(185 * alpha)))
        draw.text((tx, ty), title, font=deva, fill=rgba(cols["white"], a),
                  stroke_width=6, stroke_fill=rgba(cols["outline"], a))
    draw.line([(width // 2 - 112, rule_y), (width // 2 - 22, rule_y)],
              fill=rgba(cols["amber"], int(a * 0.9)), width=4)
    draw.line([(width // 2 + 22, rule_y), (width // 2 + 112, rule_y)],
              fill=rgba(cols["amber"], int(a * 0.9)), width=4)
    draw.polygon([(width // 2, rule_y - 8), (width // 2 + 8, rule_y),
                  (width // 2, rule_y + 8), (width // 2 - 8, rule_y)],
                 fill=rgba(cols["amber"], a))


def draw_serial_bug(draw: ImageDraw.ImageDraw, overlay: dict[str, Any], t: float,
                    style: dict[str, Any], fonts: FontBook) -> None:
    start, end = float(overlay.get("start", 0.0)), float(overlay.get("end", 1e9))
    if not (start <= t <= end):
        return
    fade_in = max(0.001, float(overlay.get("fade_in_s", 0.25)))
    fade_out = max(0.001, float(overlay.get("fade_out_s", 0.35)))
    alpha = min(1.0, (t - start) / fade_in, (end - t) / fade_out)
    if alpha <= 0.005:
        return
    width, _ = canvas_size(style)
    cols = palette(style)
    a = int(255 * alpha)
    y = int(overlay.get("y", style.get("layout", {}).get("serial_bug_y", 38)))
    pill = str(overlay.get("pill", ""))
    title = str(overlay.get("title", ""))
    pill_font = fonts.get("ui_bold", type_size(style, "serial_pill_size", 26))
    title_font = fonts.get("condensed", type_size(style, "serial_title_size", 32))
    pb = draw.textbbox((0, 0), pill, font=pill_font) if pill else (0, 0, 0, 0)
    tb = draw.textbbox((0, 0), title, font=title_font)
    pw = (pb[2] - pb[0] + 28) if pill else 0
    ph = 40
    total_w = pw + (tb[2] - tb[0]) + 12
    x0 = int((width - total_w) // 2)
    draw.rounded_rectangle([x0 - 12, y - 6, x0 + total_w + 16, y + ph + 6],
                           radius=11, fill=rgba(cols["void"], int(170 * alpha)))
    if pill:
        draw.rounded_rectangle([x0, y, x0 + pw, y + ph], radius=8, fill=rgba(cols["red"], a))
        draw.text((x0 + 14, y + 6), pill, font=pill_font, fill=rgba(cols["white"], a))
    draw.text((x0 + pw + 6, y + 4), title, font=title_font, fill=rgba(cols["white"], a),
              stroke_width=2, stroke_fill=rgba(cols["outline"], a))


def draw_big_count(draw: ImageDraw.ImageDraw, overlay: dict[str, Any], t: float,
                   style: dict[str, Any], fonts: FontBook) -> None:
    start, end = float(overlay.get("start", 0.0)), float(overlay.get("end", 1.0))
    if not (start <= t <= end):
        return
    fade_s = max(0.001, float(overlay.get("fade_s", 0.16)))
    alpha = min(1.0, (t - start) / fade_s, (end - t) / fade_s)
    if alpha <= 0.005:
        return
    cols = palette(style)
    width, _ = canvas_size(style)
    cx = float(overlay.get("cx", width / 2))
    cy = float(overlay.get("cy", 172))
    rad = float(overlay.get("radius", 82))
    colour = cols.get(str(overlay.get("colour", "amber")), cols["amber"])
    a = int(255 * alpha)
    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad],
                 fill=rgba(hexrgb_compat("#11141D"), int(220 * alpha)),
                 outline=rgba(colour, a), width=7)
    num_font = fonts.get("ui_bold", type_size(style, "number_big_size", 152))
    text = str(overlay.get("text", "4"))
    bb = draw.textbbox((0, 0), text, font=num_font)
    draw.text((cx - (bb[2] - bb[0]) / 2 + 3, cy - (bb[3] - bb[1]) / 2 - 39), text,
              font=num_font, fill=rgba((0, 0, 0), int(150 * alpha)),
              stroke_width=5, stroke_fill=rgba((0, 0, 0), int(150 * alpha)))
    draw.text((cx - (bb[2] - bb[0]) / 2, cy - (bb[3] - bb[1]) / 2 - 43), text,
              font=num_font, fill=rgba(colour, a),
              stroke_width=4, stroke_fill=rgba(cols["outline"], a))


def hexrgb_compat(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def draw_time_badge(draw: ImageDraw.ImageDraw, overlay: dict[str, Any], t: float,
                    style: dict[str, Any], fonts: FontBook) -> None:
    start, end = float(overlay.get("start", 0.0)), float(overlay.get("end", 1.0))
    if not (start <= t <= end):
        return
    fade_s = max(0.001, float(overlay.get("fade_s", 0.20)))
    alpha = min(1.0, (t - start) / fade_s, (end - t) / fade_s)
    if alpha <= 0.005:
        return
    cols = palette(style)
    width, _ = canvas_size(style)
    box = overlay.get("box") or [width // 2 - 180, 46, width // 2 + 180, 124]
    x0, y0, x1, y1 = [float(v) for v in box]
    a = int(255 * alpha)
    border = cols.get(str(overlay.get("border_colour", "amber")), cols["amber"])
    dot = cols.get(str(overlay.get("dot_colour", "red")), cols["red"])
    draw.rounded_rectangle([x0, y0, x1, y1], radius=12,
                           fill=rgba(hexrgb_compat("#0B0D13"), int(216 * alpha)),
                           outline=rgba(border, a), width=3)
    dot_a = int(255 * alpha * (0.55 + 0.45 * math.sin(t * 7.0)))
    draw.ellipse([x0 + 22, y0 + 28, x0 + 40, y0 + 46], fill=rgba(dot, dot_a))
    text = str(overlay.get("text", "07:00 PM"))
    time_font = fonts.get("condensed", type_size(style, "time_badge_size", 48))
    draw.text((x0 + 52, y0 + 17), text, font=time_font, fill=rgba(cols["white"], a))


def draw_overlay(draw: ImageDraw.ImageDraw, overlay: dict[str, Any], t: float,
                 style: dict[str, Any], fonts: FontBook) -> None:
    overlay_type = overlay.get("type")
    if overlay_type == "title":
        draw_title_overlay(draw, overlay, t, style, fonts)
    elif overlay_type == "serial_bug":
        draw_serial_bug(draw, overlay, t, style, fonts)
    elif overlay_type == "big_count":
        draw_big_count(draw, overlay, t, style, fonts)
    elif overlay_type == "time_badge":
        draw_time_badge(draw, overlay, t, style, fonts)

