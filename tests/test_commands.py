from __future__ import annotations

import json
import shutil
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1]
if str(TEMPLATE) not in sys.path:
    sys.path.insert(0, str(TEMPLATE))

from src import cli
from src.config import load_character_registry, load_style
from src.paths import SERIES_ROOT, TemplateError, load_json, write_json
from src.scaffold import new_episode, new_series
from src.script_utils import verify_caption_wording
from src.timing import build_caption_timing


SERIES = "dhundh-ki-pukaar"
ROOT = SERIES_ROOT / SERIES


class CommandTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp_series = "zz-unit-test"
        self.tmp_path = SERIES_ROOT / self.tmp_series
        shutil.rmtree(self.tmp_path, ignore_errors=True)
        self.tmp_cache = TEMPLATE / "tests" / "_timing_cache.json"
        self.tmp_cache.unlink(missing_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp_path, ignore_errors=True)
        self.tmp_cache.unlink(missing_ok=True)

    def test_new_series_and_episode(self) -> None:
        path = new_series(self.tmp_series, "Unit Test Series")
        self.assertTrue((path / "style.json").exists())
        style = load_json(path / "style.json")
        self.assertEqual(style["timing"]["backend"], "ffmpeg_silence")
        self.assertEqual(style["layout"]["confirmation_status"], "confirmed")
        self.assertEqual(style["resolution"]["width"], 1920)
        self.assertEqual(style["resolution"]["height"], 1080)
        with self.assertRaises(TemplateError):
            new_series(self.tmp_series)
        ep = new_episode(self.tmp_series, "ep01")
        self.assertTrue((ep / "assets").is_dir())
        self.assertTrue((ep / "generated").is_dir())
        self.assertFalse((path / "raw" / "ep01.txt").exists())
        self.assertFalse((path / "raw" / "ep01.mp3").exists())

    def test_missing_raw_inputs_stops_cleanly(self) -> None:
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = cli.main(["make-video", SERIES, "ep99"])
        self.assertEqual(rc, 2)
        self.assertIn("requires both raw inputs", err.getvalue())
        self.assertFalse((ROOT / "episodes" / "ep99").exists())

    def test_stable_ts_is_optional_flag(self) -> None:
        parser = cli.build_parser()
        default_args = parser.parse_args(["make-video", SERIES, "ep01"])
        stable_args = parser.parse_args(["make-video", SERIES, "ep01", "--stable-ts"])
        self.assertFalse(default_args.stable_ts)
        self.assertTrue(stable_args.stable_ts)

    def test_fallback_timing_and_cache_reuse(self) -> None:
        script = (ROOT / "raw" / "ep01.txt").read_text(encoding="utf-8")
        vo = ROOT / "raw" / "ep01.mp3"
        style = load_style(SERIES)
        style = json.loads(json.dumps(style))
        first, info1 = build_caption_timing(
            series=SERIES, episode="ep01", vo_path=vo, script_text=script,
            style=style, cache_path=self.tmp_cache, force=True,
        )
        self.assertEqual(first["backend"], "ffmpeg_silence")
        self.assertFalse(first["fallback_used"])
        self.assertAlmostEqual(first["vo"]["duration_s"], 43.885688, places=4)
        self.assertTrue(first["wording_check"]["ok"])
        self.assertTrue(verify_caption_wording(script, first["phrases"])[0])
        second, info2 = build_caption_timing(
            series=SERIES, episode="ep01", vo_path=vo, script_text=script,
            style=style, cache_path=self.tmp_cache, force=False,
        )
        self.assertFalse(info1["cache_hit"])
        self.assertTrue(info2["cache_hit"])
        self.assertEqual(second["backend"], "ffmpeg_silence")

    def test_draft_approve_render_gate_and_episode_approval(self) -> None:
        new_series(self.tmp_series)
        style_path = self.tmp_path / "style.json"
        style = load_json(style_path)
        style["timing"]["backend"] = "ffmpeg_silence"
        write_json(style_path, style)
        new_episode(self.tmp_series, "ep01")
        shutil.copy2(ROOT / "raw" / "ep01.txt", self.tmp_path / "raw" / "ep01.txt")
        shutil.copy2(ROOT / "raw" / "ep01.mp3", self.tmp_path / "raw" / "ep01.mp3")
        out, err = StringIO(), StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            rc = cli.main(["make-video", self.tmp_series, "ep01"])
        self.assertEqual(rc, 2)
        draft_path = self.tmp_path / "episodes" / "ep01" / "storyboard.draft.json"
        self.assertTrue(draft_path.exists())
        draft = load_json(draft_path)
        self.assertEqual(draft["timing"]["mode"], "follow_voiceover")
        self.assertAlmostEqual(draft["timing"]["duration_s"], 43.885688, places=4)
        self.assertTrue(verify_caption_wording(
            (self.tmp_path / "raw" / "ep01.txt").read_text(encoding="utf-8"), draft["captions"]
        )[0])
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(["approve-storyboard", self.tmp_series, "ep01"]), 0)
        # Still blocked because orientation and new visuals are unresolved.
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(["make-video", self.tmp_series, "ep01", "--preview"]), 2)

        # Simulate a finished render to test the post-approval canon update.
        generated = self.tmp_path / "episodes" / "ep01" / "generated"
        (generated / "output.mp4").write_bytes(b"placeholder-test-video")
        sb_path = self.tmp_path / "episodes" / "ep01" / "storyboard.json"
        sb = load_json(sb_path)
        sb["summary"] = "Test episode summary."
        sb["character_status_updates"] = {"aarav": "Test status update."}
        write_json(sb_path, sb)
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(cli.main(["approve-episode", self.tmp_series, "ep01", "output"]), 0)
        self.assertIn("Test episode summary.", (self.tmp_path / "story-so-far.md").read_text(encoding="utf-8"))
        registry = load_character_registry(self.tmp_series)
        self.assertEqual(registry["characters"], [])

    def test_legacy_storyboard_is_approved_exactly_once_by_command(self) -> None:
        draft = load_json(ROOT / "episodes" / "ep01" / "storyboard.draft.json")
        self.assertEqual(len(draft["shots"]), 15)
        self.assertEqual(len(draft["captions"]), 16)
        ok, message = verify_caption_wording((ROOT / "raw" / "ep01.txt").read_text(encoding="utf-8"), draft["captions"])
        self.assertTrue(ok, message)


if __name__ == "__main__":
    unittest.main()
