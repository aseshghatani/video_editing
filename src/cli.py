from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from .approvals import approve_episode
from .config import load_character_registry, load_style
from .paths import (
    RENDER_LOG_PATH,
    TemplateError,
    draft_storyboard_path,
    episode_dir,
    generated_dir,
    load_json,
    raw_script_path,
    raw_voiceover_path,
    storyboard_path,
)
from .render_log import RenderLog
from .scaffold import new_episode, new_series
from .script_utils import detect_characters, verify_caption_wording
from .storyboard import (
    approve_storyboard_draft,
    create_draft_storyboard,
    is_legacy_ep01,
    validate_storyboard,
)
from .timing import build_caption_timing


def _print_character_report(detection: dict[str, Any], registry: dict[str, Any]) -> bool:
    print("Characters found in script:")
    if not detection["known"] and not detection["new"]:
        print("  (none matched by name)")
    for entry in detection["known"]:
        print(f"  - {entry['display_name']} [{entry['id']}], visual={entry['visual_status']}, mentions={entry['mentions']}")
    for entry in detection["new"]:
        print(f"  - NEW / UNAPPROVED: {entry['name']} (explicit tag)")
    return bool(detection["new"])


def _make_video(args: argparse.Namespace) -> int:
    series, episode = args.series, args.episode
    script_path = raw_script_path(series, episode)
    vo_path = raw_voiceover_path(series, episode)
    missing = [str(path) for path in (script_path, vo_path) if not path.exists()]
    if missing:
        print("ERROR: make-video requires both raw inputs; raw/ is never modified.", file=sys.stderr)
        for path in missing:
            print(f"  missing: {path}", file=sys.stderr)
        return 2

    ep_dir = episode_dir(series, episode, must_exist=False)
    (ep_dir / "assets").mkdir(parents=True, exist_ok=True)
    generated_dir(series, episode)

    style = load_style(series)
    registry = load_character_registry(series)
    script_text = script_path.read_text(encoding="utf-8")
    detection = detect_characters(script_text, registry)
    _print_character_report(detection, registry)
    orientation = style.get("layout", {}).get("confirmation_status", "pending")
    res = style["resolution"]
    print(f"Orientation: {res['width']}x{res['height']} (confirmation_status={orientation})")

    sb_path = storyboard_path(series, episode)
    draft_path = draft_storyboard_path(series, episode)
    timing: dict[str, Any] | None = None
    caption_cache = generated_dir(series, episode) / "captions.timed.json"
    legacy = is_legacy_ep01(series, episode, script_path, vo_path)

    if not sb_path.exists():
        if legacy:
            timing_summary = "legacy exact accepted captions (93 script words, including restored 'subah')"
        else:
            timing, cache_info = build_caption_timing(
                series=series,
                episode=episode,
                vo_path=vo_path,
                script_text=script_text,
                style=style,
                cache_path=caption_cache,
                script_path=script_path,
                force=args.force_timing,
                force_stable_ts=bool(getattr(args, "stable_ts", False)),
            )
            timing_summary = (
                f"backend={timing['backend']} cache_hit={cache_info['cache_hit']} "
                f"duration={timing['vo']['duration_s']:.3f}s"
            )
            if timing["backend"] == "stable_ts":
                timing_summary += (
                    f" model={timing.get('stable_ts_model')}"
                    f" device={timing.get('stable_ts_device')}"
                    f" prompt_mode={timing.get('stable_ts_prompt_mode')}"
                )

        should_redraft = args.redraft or not draft_path.exists()
        if should_redraft:
            draft, draft_path = create_draft_storyboard(
                series=series,
                episode=episode,
                script_path=script_path,
                vo_path=vo_path,
                script_text=script_text,
                style=style,
                registry=registry,
                timing=timing,
                caption_cache_path=caption_cache,
            )
            print(f"Drafted storyboard: {draft_path}")
        else:
            draft = load_json(draft_path)
            print(f"Using existing draft storyboard: {draft_path}")

        print(f"Caption timing: {timing_summary}")
        print(f"Shots: {len(draft.get('shots', []))}")
        print(f"Duration: {draft.get('timing', {}).get('duration_s')}s")
        ok, message = verify_caption_wording(script_text, draft.get("captions", []))
        print(f"Caption wording: {'PASS' if ok else 'FAIL'} — {message}")
        if timing is not None:
            if timing.get("backend") == "stable_ts":
                unheard = timing.get("unheard_words", [])
                if unheard:
                    preview = ", ".join(str(item.get("text", "")) for item in unheard[:25])
                    if len(unheard) > 25:
                        preview += f", ... (+{len(unheard) - 25} more)"
                    print(
                        f"Heard check: {len(unheard)} script word(s) not matched by stable-ts "
                        f"(kept script wording; review if actually spoken): {preview}"
                    )
                else:
                    print("Heard check: every script word matched stable-ts output.")
                low_conf = timing.get("low_confidence_words", [])
                if low_conf:
                    print(f"Low-confidence ASR matches: {len(low_conf)} word(s); timings kept, review if needed.")
            else:
                print(
                    "Heard check: skipped (simple speech-interval timing is the default; "
                    "pass --stable-ts to use optional ASR review)."
                )
        new_visuals = draft.get("new_visuals_needed", [])
        if new_visuals:
            print("New visuals needing coding:")
            for item in new_visuals:
                print(f"  - {item.get('shot', '?')}: {item.get('suggested_component', '?')} — {item.get('description', '')}")
        else:
            print("New visuals needing coding: none")
        if detection["new"]:
            print("ACTION REQUIRED: approve or add new characters before approving the storyboard.")
        print("Review the character sheet and storyboard draft, then run:")
        print(f"  approve-storyboard {series} {episode}")
        return 2

    storyboard = load_json(sb_path)
    problems = validate_storyboard(
        storyboard=storyboard,
        script_text=script_text,
        registry=registry,
        style=style,
        for_render=True,
    )
    if problems:
        print("STOP: rendering is gated:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        if storyboard.get("approval", {}).get("status") != "approved":
            print(f"Review {draft_path if draft_path.exists() else sb_path}, then run approve-storyboard.", file=sys.stderr)
        if storyboard.get("orientation_confirmed") is not True or orientation != "confirmed":
            print("Output orientation must be confirmed in style.json before layouts can render.", file=sys.stderr)
        return 2

    # Full/preview rendering is implemented in pipeline.py once orientation is confirmed.
    from .pipeline import run_pipeline

    result = run_pipeline(
        series=series,
        episode=episode,
        storyboard=storyboard,
        style=style,
        preview=bool(args.preview),
        script_path=script_path,
        vo_path=vo_path,
    )
    print(f"Render status: {result.get('status')}")
    if result.get("output"):
        print(f"Output: {result['output']}")
    if result.get("contact_sheet"):
        print(f"Contact sheet: {result['contact_sheet']}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="horror-template", description="Reusable horror-story video template")
    sub = parser.add_subparsers(dest="command", required=True)

    p_series = sub.add_parser("new-series", help="Create a new series scaffold")
    p_series.add_argument("series")
    p_series.add_argument("--title", default=None)

    p_episode = sub.add_parser("new-episode", help="Create an episode folder")
    p_episode.add_argument("series")
    p_episode.add_argument("episode")

    p_make = sub.add_parser("make-video", help="Validate inputs, draft/approve storyboard and render")
    p_make.add_argument("series")
    p_make.add_argument("episode")
    p_make.add_argument("--preview", action="store_true", help="Render a fast contact-sheet preview")
    p_make.add_argument("--redraft", action="store_true", help="Regenerate storyboard.draft.json")
    p_make.add_argument("--force-timing", action="store_true", help="Ignore cached caption timing")
    p_make.add_argument(
        "--stable-ts",
        action="store_true",
        help="Optional: use stable-ts ASR alignment instead of the default simple speech-interval timing",
    )

    p_approve_sb = sub.add_parser("approve-storyboard", help="Promote approved draft to storyboard.json")
    p_approve_sb.add_argument("series")
    p_approve_sb.add_argument("episode")

    p_approve_ep = sub.add_parser("approve-episode", help="Update story-so-far and character status after approval")
    p_approve_ep.add_argument("series")
    p_approve_ep.add_argument("episode")
    p_approve_ep.add_argument("version", nargs="?", default="output")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "new-series":
            path = new_series(args.series, args.title)
            print(f"Created series: {path}")
            return 0
        if args.command == "new-episode":
            new_episode(args.series, args.episode)
            return 0
        if args.command == "make-video":
            return _make_video(args)
        if args.command == "approve-storyboard":
            path = approve_storyboard_draft(args.series, args.episode)
            print(f"Approved storyboard: {path}")
            return 0
        if args.command == "approve-episode":
            result = approve_episode(args.series, args.episode, args.version)
            print(f"Episode approved and canon updated: {result['output']}")
            return 0
    except TemplateError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
