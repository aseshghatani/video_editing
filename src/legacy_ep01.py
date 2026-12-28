from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ACCEPTED_SCRIPT_SHA256 = "132B8692807CBCB30A62DF7051613A2DF776DFFF3D88831499B06F0612A92513"
ACCEPTED_VO_SHA256 = "7D7CCB936517E85C01FF407539A3F33527EBFDF83EB83920503B4EA0073DD7C5"


SHOTS: list[dict[str, Any]] = [
    {
        "id": "S01", "start": 0.00, "end": 3.33,
        "summary": "Bungalow exterior under the moon; four amber-window silhouettes; title card.",
        "scene": {"type": "bungalow_exterior", "params": {"window_figures": 4}},
        "camera": {"zoom_from": 1.000, "zoom_to": 1.075, "cx": 0.50, "cy": 0.53, "easing": "smoothstep"},
        "transition_in": "fade_in", "transition_out": "hard_cut",
        "visual_note": "Establish the four-person household before the count breaks.",
    },
    {
        "id": "S02", "start": 3.33, "end": 5.49,
        "summary": "Tighter push-in on the bungalow window; large amber 4 count badge.",
        "scene": {"type": "bungalow_exterior", "params": {"window_figures": 4}},
        "camera": {"zoom_from": 1.440, "zoom_to": 1.540, "cx": 0.51, "cy": 0.49, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Count badge 4 must remain crisp over the amber window.",
    },
    {
        "id": "S03", "start": 5.49, "end": 5.89,
        "summary": "Aarav portrait; 'Main.'",
        "scene": {"type": "character_portrait", "character": "aarav", "params": {"closeup": False}},
        "camera": {"zoom_from": 1.000, "zoom_to": 1.025, "cx": 0.50, "cy": 0.50, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "One-beat identity portrait.",
    },
    {
        "id": "S04", "start": 5.89, "end": 6.89,
        "summary": "Mina Mashi portrait.",
        "scene": {"type": "character_portrait", "character": "mina-mashi", "params": {"closeup": False}},
        "camera": {"zoom_from": 1.000, "zoom_to": 1.030, "cx": 0.50, "cy": 0.50, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Stern, warm aunt; white sari and red bindi.",
    },
    {
        "id": "S05", "start": 6.89, "end": 8.55,
        "summary": "Kancha Kaka portrait.",
        "scene": {"type": "character_portrait", "character": "kancha-kaka", "params": {"closeup": False}},
        "camera": {"zoom_from": 1.000, "zoom_to": 1.035, "cx": 0.50, "cy": 0.50, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Quiet caretaker in ochre-brown clothing.",
    },
    {
        "id": "S06", "start": 8.55, "end": 11.17,
        "summary": "Pemba portrait.",
        "scene": {"type": "character_portrait", "character": "pemba", "params": {"closeup": False}},
        "camera": {"zoom_from": 1.000, "zoom_to": 1.045, "cx": 0.50, "cy": 0.50, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Young housekeeper in dark green jacket.",
    },
    {
        "id": "S07", "start": 11.17, "end": 12.19,
        "summary": "Four full-body figures under the moon, each with a numbered count badge.",
        "scene": {
            "type": "four_figures",
            "characters": ["aarav", "mina-mashi", "kancha-kaka", "pemba"],
            "params": {"number_badges": True},
        },
        "camera": {"zoom_from": 1.000, "zoom_to": 1.040, "cx": 0.50, "cy": 0.55, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Chapter-tableau view of the four-person count.",
    },
    {
        "id": "S08", "start": 12.19, "end": 13.18,
        "summary": "Overhead four-bed room; four sleeping figures and count badges.",
        "scene": {
            "type": "bedroom_four_beds",
            "characters": ["aarav", "mina-mashi", "kancha-kaka", "pemba"],
            "params": {"number_badges": True},
        },
        "camera": {"zoom_from": 1.000, "zoom_to": 1.045, "cx": 0.50, "cy": 0.55, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Second count: four beds.",
    },
    {
        "id": "S09", "start": 13.18, "end": 14.39,
        "summary": "Doorway with warm under-door light and four numbered pairs of slippers.",
        "scene": {"type": "doorway_chappals", "params": {"pairs": 4, "number_badges": True}},
        "camera": {"zoom_from": 1.000, "zoom_to": 1.050, "cx": 0.50, "cy": 0.55, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Third count: four pairs of slippers.",
    },
    {
        "id": "S10", "start": 14.39, "end": 19.80,
        "summary": "Hanging iron bell on the verandah; 07:00 PM badge; bell tolls and sound rings spread.",
        "scene": {
            "type": "verandah_bell",
            "params": {"toll_time": 17.05, "ring_until": 18.65, "rest_swing": 1.1},
        },
        "camera": {"zoom_from": 1.000, "zoom_to": 1.085, "cx": 0.50, "cy": 0.50, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Bell swings after the 17.05s toll; amber rings fade over 1.55s.",
    },
    {
        "id": "S11", "start": 19.80, "end": 23.69,
        "summary": "Five red tea cups land one by one on the verandah rail; the fifth ring turns crimson.",
        "scene": {
            "type": "verandah_five_cups",
            "params": {
                "count": 5,
                "cup_times": [20.02, 20.47, 20.92, 21.37, 21.72],
                "final_ring_colour": "red",
            },
        },
        "camera": {"zoom_from": 1.000, "zoom_to": 1.050, "cx": 0.50, "cy": 0.56, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Count mismatch payoff: 4 expected, 5 shown. Fifth count ring uses crimson.",
    },
    {
        "id": "S12", "start": 23.69, "end": 26.01,
        "summary": "Closer Kancha Kaka portrait delivering the warning.",
        "scene": {"type": "character_portrait", "character": "kancha-kaka", "params": {"closeup": True}},
        "camera": {"zoom_from": 1.200, "zoom_to": 1.320, "cx": 0.50, "cy": 0.50, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Hold on the warning; no mouth animation or gore.",
    },
    {
        "id": "S13", "start": 26.01, "end": 29.57,
        "summary": "One steaming fifth cup on the verandah rail; faint fog silhouette behind it.",
        "scene": {
            "type": "verandah_single_cup",
            "character": "naam-chor",
            "params": {"stage": 0, "eye_alpha": 0.0, "dry": False},
        },
        "camera": {"zoom_from": 1.000, "zoom_to": 1.045, "cx": 0.50, "cy": 0.55, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Threat withheld as a barely visible silhouette.",
    },
    {
        "id": "S14", "start": 29.57, "end": 32.28,
        "summary": "Silhouette larger; two pale eyes fade in from 30.58s; cup still hot.",
        "scene": {
            "type": "verandah_single_cup",
            "character": "naam-chor",
            "params": {
                "stage": 1,
                "eye_alpha_from": 0.0, "eye_alpha_to": 1.0,
                "eye_reveal_start": 30.58, "eye_reveal_duration": 0.55, "dry": False,
            },
        },
        "camera": {"zoom_from": 1.050, "zoom_to": 1.110, "cx": 0.50, "cy": 0.55, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "hard_cut",
        "visual_note": "Eye reveal is gradual; cup remains hot.",
    },
    {
        "id": "S15", "start": 32.28, "end": 35.00,
        "summary": "Dry/dark fifth cup with muddy thumbprint; eyes remain; final warning and fade out.",
        "scene": {
            "type": "verandah_single_cup",
            "character": "naam-chor",
            "params": {"stage": 2, "eye_alpha": 1.0, "dry": True},
        },
        "camera": {"zoom_from": 1.080, "zoom_to": 1.140, "cx": 0.50, "cy": 0.55, "easing": "smoothstep"},
        "transition_in": "hard_cut", "transition_out": "fade_out",
        "visual_note": "Final anomaly: steaming cup becomes dry/dark; muddy thumbprint; fade to dark.",
    },
]


OVERLAYS: list[dict[str, Any]] = [
    {
        "type": "title", "start": 0.18, "end": 3.16, "fade_s": 0.35,
        "eyebrow": "KAHANI NO. 01", "title": "धुंध की पुकार", "rule_y": 248,
    },
    {
        "type": "serial_bug", "start": 3.33, "end": 34.45, "fade_in_s": 0.25, "fade_out_s": 0.35,
        "pill": "PART 01", "title": "  DHUNDH KI PUKAAR", "y": 38,
    },
    {
        "type": "big_count", "start": 3.34, "end": 5.44, "fade_s": 0.16,
        "text": "4", "cx": 960, "cy": 172, "radius": 82, "colour": "amber",
    },
    {
        "type": "time_badge", "start": 14.45, "end": 19.74, "fade_s": 0.20,
        "text": "07:00 PM", "box": [1432, 42, 1788, 122], "dot_colour": "red", "border_colour": "amber",
    },
    {"type": "fade_in", "start": 0.0, "end": 0.24},
    {"type": "fade_out", "start": 34.38, "end": 34.93},
]


AUDIO_TIMELINE: dict[str, Any] = {
    "mode": "legacy_explicit_timeline",
    "duration_s": 35.0,
    "tempo": 1.07,
    "lead_in_s": 0.08,
    "tail_s": 0.594,
    "groups": [
        ["P01", 0.122857, 3.367279], ["P02", 3.942041, 6.057687],
        ["P03", 6.694739, 7.035510], ["P04", 7.572948, 8.520249],
        ["P05", 9.005986, 10.672177], ["P06", 11.108639, 13.059433],
        ["P07", 14.989615, 15.966054], ["P08", 16.457256, 17.408435],
        ["P09", 17.992812, 19.051995], ["P10", 20.539864, 23.261950],
        ["P11", 23.442540, 26.197755], ["P12", 26.981973, 31.010612],
        ["P13", 31.592562, 33.948844], ["P14", 34.446304, 38.016576],
        ["P15", 38.463061, 41.061497], ["P16", 41.396281, 43.674739],
    ],
    "gaps": [0.08, 0.22, 0.18, 0.10, 0.10, 0.10, 0.80, 0.10, 0.10, 0.22, 0.12, 0.18, 0.12, 0.12, 0.22, 0.28, 0.594],
    "cues": [
        {"type": "whistle", "at": 0.18, "duration_s": 3.25, "gain": 0.038},
        {"type": "bell", "at": 17.05, "duration_s": 4.35, "gain": 0.145},
        {"type": "cup_landing", "at": 20.02, "gain": 0.068, "final": False},
        {"type": "cup_landing", "at": 20.47, "gain": 0.068, "final": False},
        {"type": "cup_landing", "at": 20.92, "gain": 0.068, "final": False},
        {"type": "cup_landing", "at": 21.37, "gain": 0.068, "final": False},
        {"type": "cup_landing", "at": 21.72, "gain": 0.068, "final": True},
        {"type": "boom", "at": 21.72, "duration_s": 1.6, "gain": 0.105},
        {"type": "boom", "at": 32.28, "duration_s": 2.1, "gain": 0.145},
        {"type": "silence_pocket", "start": 31.88, "end": 32.20, "ramp_s": 0.16, "gain": 0.06},
    ],
}


def accepted_captions() -> list[dict[str, Any]]:
    path = Path(__file__).resolve().parent / "data" / "ep01_captions.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    phrases: list[dict[str, Any]] = []
    for item in raw:
        chunks = []
        tokens = []
        for chunk in item["chunks"]:
            words = []
            for word in chunk:
                colour = word["colour"]
                role = "danger" if colour == "red" else "amber" if colour == "amber" else "neutral"
                words.append({"text": word["text"], "role": role, "colour": colour, "bold": bool(word["bold"])})
                tokens.append(word["text"])
            chunks.append(words)
        phrases.append({"start": item["start"], "end": item["end"], "tokens": tokens, "chunks": chunks})
    return phrases


def build_legacy_ep01_storyboard(
    *,
    script_sha256: str,
    vo_sha256: str,
    script_path: str = "raw/ep01.txt",
    vo_path: str = "raw/ep01.mp3",
    orientation_confirmed: bool = False,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "series": "dhundh-ki-pukaar",
        "episode": "ep01",
        "title": "7 Baje Ki Ghanti — accepted 35-second hook",
        "summary": "The accepted 35-second hook: four people, four beds, four slipper pairs, then a fifth tea cup and a warning about the fog.",
        "approval": {"status": "draft", "approved_at": None, "approved_by": None},
        "orientation_confirmed": orientation_confirmed,
        "legacy_exception": {
            "enabled": True,
            "reason": "Exact reconstruction of the user-accepted 35-second EP01 hook with pitch-preserving 1.07x VO timing.",
            "accepted_script_sha256": ACCEPTED_SCRIPT_SHA256,
            "accepted_vo_sha256": ACCEPTED_VO_SHA256,
            "actual_script_sha256": script_sha256,
            "actual_vo_sha256": vo_sha256,
        },
        "timing": {
            "mode": "legacy_explicit_timeline",
            "duration_s": 35.0,
            "fps": 30,
            "script_path": script_path,
            "vo_path": vo_path,
            "caption_source": "accepted_ep01_exact_captions",
            "caption_cache": "generated/captions.timed.json",
        },
        "characters": [
            {"id": "aarav", "visual_status": "approved"},
            {"id": "mina-mashi", "visual_status": "approved"},
            {"id": "kancha-kaka", "visual_status": "approved"},
            {"id": "pemba", "visual_status": "approved"},
            {"id": "naam-chor", "visual_status": "partial_only", "note": "Silhouette and pale eyes only; no full reveal."},
        ],
        "shots": SHOTS,
        "overlays": OVERLAYS,
        "captions": accepted_captions(),
        "caption_rules": {
            "max_words_per_chunk": 4,
            "wording_source": "raw/ep01.txt",
            "preserve_exact_script_tokens": True,
        },
        "audio": AUDIO_TIMELINE,
        "new_visuals_needed": [],
        "visual_components_used": [
            "bungalow_exterior", "character_portrait", "four_figures", "bedroom_four_beds",
            "doorway_chappals", "verandah_bell", "verandah_five_cups", "verandah_single_cup",
        ],
    }
