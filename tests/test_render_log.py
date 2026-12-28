from __future__ import annotations

import csv
import json
import shutil
import sys
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1]
if str(TEMPLATE) not in sys.path:
    sys.path.insert(0, str(TEMPLATE))

from src.render_log import COLUMNS, RenderLog


class RenderLogTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = TEMPLATE / "tests" / "_render_log_tmp"
        shutil.rmtree(self.tmp, ignore_errors=True)
        self.tmp.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_append_and_read(self) -> None:
        path = self.tmp / "renders.csv"
        log = RenderLog(path)
        row = log.append(
            series="demo",
            episode="ep01",
            version="output",
            settings={"width": 1080, "height": 1920, "fps": 30},
            video_length_s=35.0,
            fps=30,
            workers=6,
            encoder="libx264",
            audio_s=1.2,
            captions_s=0.4,
            drawing_s=3.1,
            encoding_s=2.2,
            total_s=6.9,
            file_size_bytes=12345,
            status="success",
            error="",
        )
        self.assertEqual(row["series"], "demo")
        with path.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), 1)
        self.assertEqual(list(rows[0].keys()), COLUMNS)
        self.assertEqual(json.loads(rows[0]["settings_json"])["fps"], 30)
        self.assertEqual(rows[0]["status"], "success")

    def test_failed_row_flattens_error(self) -> None:
        log = RenderLog(self.tmp / "renders.csv")
        row = log.append(
            series="demo",
            episode="ep01",
            status="failed",
            error="line one\nline two",
        )
        self.assertEqual(row["error"], "line one line two")


if __name__ == "__main__":
    unittest.main()
