from __future__ import annotations

import sys
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1]
if str(TEMPLATE) not in sys.path:
    sys.path.insert(0, str(TEMPLATE))

from src.script_utils import token_similarity
from src.timing import (
    _align_tokens_to_asr,
    _max_word_gap_s,
    _prefer_noprompt_candidate,
)


class TimingAlignmentTests(unittest.TestCase):
    def test_hinglish_and_devanagari_tokens_match(self) -> None:
        for script_token, asr_token in [
            ("Bhimkhola", "भिम्कोला"),
            ("Kancha", "कांचा"),
            ("raat", "रात"),
            ("bungalow", "बंगलो"),
            ("subah", "सुभा"),
        ]:
            self.assertGreaterEqual(token_similarity(script_token, asr_token), 0.66, (script_token, asr_token))
        self.assertLess(token_similarity("bungalow", "नहीं"), 0.40)

    def test_align_groups_merged_asr_words_and_flags_missing_word(self) -> None:
        script_tokens = ["Bhimkhola", "us", "raat", "sirf", "chaar", "log", "bahut"]
        asr_words = [
            {"word": "भिम्कोला", "start": 0.2, "end": 0.7},
            {"word": "उसराद", "start": 0.9, "end": 1.4},
            {"word": "सरफ", "start": 1.6, "end": 2.0},
            {"word": "चार", "start": 2.2, "end": 2.6},
            {"word": "लोग", "start": 2.8, "end": 3.1},
        ]
        aligned, ratio = _align_tokens_to_asr(script_tokens, asr_words, 5.0)
        by_text = {item["text"]: item for item in aligned}
        self.assertEqual(len(aligned), len(script_tokens))
        self.assertAlmostEqual(ratio, 6 / 7, places=4)
        self.assertTrue(by_text["us"]["heard"])
        self.assertTrue(by_text["raat"]["heard"])
        self.assertEqual(by_text["us"]["source"], "stable_ts_grouped")
        self.assertEqual(by_text["raat"]["source"], "stable_ts_grouped")
        self.assertGreaterEqual(by_text["us"]["start"], 0.9)
        self.assertLessEqual(by_text["raat"]["end"], 1.4)
        self.assertFalse(by_text["bahut"]["heard"])
        self.assertEqual(by_text["bahut"]["source"], "gap_interpolated")

    def test_align_prompted_hinglish_words_exactly(self) -> None:
        script_tokens = ["Bhimkhola", "Tea", "Estate", "ke", "is", "purane"]
        asr_words = [
            {"word": "Bhimkhola", "start": 0.22, "end": 0.62},
            {"word": "Tea", "start": 0.62, "end": 0.92},
            {"word": "Estate", "start": 0.92, "end": 1.26},
            {"word": "ke", "start": 1.26, "end": 1.54},
            {"word": "is", "start": 1.54, "end": 2.00},
            {"word": "purane", "start": 2.00, "end": 2.50},
        ]
        aligned, ratio = _align_tokens_to_asr(script_tokens, asr_words, 3.0)
        self.assertEqual(ratio, 1.0)
        self.assertTrue(all(item["heard"] and item["source"] == "stable_ts" for item in aligned))
        self.assertEqual([round(item["start"], 2) for item in aligned], [0.22, 0.62, 0.92, 1.26, 1.54, 2.0])

    def test_max_word_gap_detects_missing_span(self) -> None:
        asr_words = [
            {"word": "a", "start": 0.2, "end": 1.0},
            {"word": "b", "start": 2.0, "end": 2.5},
            {"word": "c", "start": 11.5, "end": 12.0},
        ]
        self.assertAlmostEqual(_max_word_gap_s(asr_words, 20.0), 9.0, places=4)
        self.assertAlmostEqual(_max_word_gap_s([], 7.5), 7.5, places=4)

    def test_noprompt_candidate_selected_only_when_better(self) -> None:
        prompt = {"ok": True, "ratio": 0.52, "max_gap_s": 22.0}
        noprompt = {"ok": True, "ratio": 0.95, "max_gap_s": 3.0}
        self.assertTrue(_prefer_noprompt_candidate(prompt, noprompt))
        self.assertFalse(_prefer_noprompt_candidate(noprompt, prompt))
        close_prompt = {"ok": True, "ratio": 0.90, "max_gap_s": 9.0}
        close_noprompt = {"ok": True, "ratio": 0.902, "max_gap_s": 2.0}
        self.assertTrue(_prefer_noprompt_candidate(close_prompt, close_noprompt))
        self.assertFalse(
            _prefer_noprompt_candidate(
                {"ok": True, "ratio": 0.90, "max_gap_s": 2.0},
                {"ok": True, "ratio": 0.902, "max_gap_s": 9.0},
            )
        )


if __name__ == "__main__":
    unittest.main()
