from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw

from .common import FontBook, canvas_size, draw_fog_layer, draw_pine, hexrgb, sky_base
from .scenes_rooms import build_chappals_background, build_four_beds_background
from .scenes_single import build_single_cup_background, render_single_cup_scene
from .scenes_verandah import (
    build_bell_background,
    build_cups_background,
    render_bell_scene,
    render_cups_scene,
)
from .scenes_world import (
    build_bungalow_background,
    build_four_figures_background,
    draw_portrait_background,
    render_portrait_scene,
)


def _generic_night_background(style: dict[str, Any]) -> Image.Image:
    width, height = canvas_size(style)
    image = sky_base(style, horizon=720, moon=(420, 190, 84))
    image = draw_fog_layer(image, 650, alpha=40, phase=0.4, height=200)
    draw = ImageDraw.Draw(image)
    for x, base_y, h, w, col in [
        (100, 830, 430, 200, hexrgb("#091316")),
        (1840, 830, 450, 210, hexrgb("#091316")),
    ]:
        draw_pine(draw, x, base_y, h, w, col)
    draw.polygon(
        [(0, 824), (width * 0.25, 792), (width * 0.52, 812),
         (width * 0.78, 788), (width, 812), (width, height), (0, height)],
        fill=hexrgb("#0A1117"),
    )
    return image


def _compose_suggested(scene: dict[str, Any]) -> str:
    if scene.get("type") != "compose":
        return ""
    return str((scene.get("params") or {}).get("suggested_component", ""))


def build_static_background(scene: dict[str, Any], style: dict[str, Any],
                            fonts: FontBook | None = None) -> Image.Image:
    scene_type = scene.get("type")
    params = scene.get("params") or {}
    if scene_type == "compose":
        suggested = _compose_suggested(scene)
        if suggested == "bungalow_exterior":
            return build_bungalow_background(style, params)
        if suggested == "character_portrait":
            return draw_portrait_background(style, bool(params.get("closeup", False)))
        if suggested == "four_figures":
            return build_four_figures_background(style, fonts, params)
        if suggested == "bedroom_four_beds":
            return build_four_beds_background(style, fonts, params)
        if suggested == "doorway_chappals":
            return build_chappals_background(style, fonts, params)
        if suggested == "verandah_bell":
            return build_bell_background(style, params)
        if suggested == "verandah_five_cups":
            return build_cups_background(style, params)
        if suggested == "verandah_single_cup":
            return build_single_cup_background(style, params)
        return _generic_night_background(style)
    if scene_type == "bungalow_exterior":
        return build_bungalow_background(style, params)
    if scene_type == "character_portrait":
        return draw_portrait_background(style, bool(params.get("closeup", False)))
    if scene_type == "four_figures":
        return build_four_figures_background(style, fonts, params)
    if scene_type == "bedroom_four_beds":
        return build_four_beds_background(style, fonts, params)
    if scene_type == "doorway_chappals":
        return build_chappals_background(style, fonts, params)
    if scene_type == "verandah_bell":
        return build_bell_background(style, params)
    if scene_type == "verandah_five_cups":
        return build_cups_background(style, params)
    if scene_type == "verandah_single_cup":
        return build_single_cup_background(style, params)
    raise ValueError(f"Unsupported scene type: {scene_type}")


def render_scene(scene: dict[str, Any], t: float, shot: dict[str, Any], timing_mode: str,
                 style: dict[str, Any], fonts: FontBook, bg: Image.Image) -> Image.Image:
    scene_type = scene.get("type")
    params = scene.get("params") or {}
    if scene_type == "compose":
        suggested = _compose_suggested(scene)
        if suggested in {"bungalow_exterior", "four_figures", "bedroom_four_beds", "doorway_chappals"}:
            return bg.copy()
        if suggested == "character_portrait":
            character = params.get("character") or (scene.get("characters") or [None])[0]
            if not character:
                return bg.copy()
            return render_portrait_scene(style, str(character), bool(params.get("closeup", False)))
        if suggested == "verandah_bell":
            return render_scene({**scene, "type": "verandah_bell"}, t, shot, timing_mode, style, fonts, bg)
        if suggested == "verandah_five_cups":
            return render_scene({**scene, "type": "verandah_five_cups"}, t, shot, timing_mode, style, fonts, bg)
        if suggested == "verandah_single_cup":
            return render_scene({**scene, "type": "verandah_single_cup"}, t, shot, timing_mode, style, fonts, bg)
        return bg.copy()
    if scene_type == "character_portrait":
        character = scene.get("character") or params.get("character")
        if not character:
            raise ValueError("character_portrait requires scene.character")
        return render_portrait_scene(style, str(character), bool(params.get("closeup", False)))
    if scene_type == "verandah_bell":
        if timing_mode == "legacy_explicit_timeline":
            toll = float(params.get("toll_time", float(shot.get("start", 0.0)) + 2.0))
            ring_until = float(params.get("ring_until", toll + 1.55))
        else:
            start = float(shot.get("start", 0.0))
            end = float(shot.get("end", start + 1.0))
            toll = start + 0.38 * max(0.1, end - start)
            ring_until = min(end, toll + 1.55)
        return render_bell_scene(style, t, toll, ring_until,
                                 float(params.get("rest_swing", 1.1)), bg)
    if scene_type == "verandah_five_cups":
        return render_cups_scene(style, fonts, t, params, shot, timing_mode, bg)
    if scene_type == "verandah_single_cup":
        return render_single_cup_scene(style, t, params, shot, timing_mode, bg)
    return bg.copy()

