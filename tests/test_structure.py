from __future__ import annotations

import sys
import unittest
from pathlib import Path


TEMPLATE = Path(__file__).resolve().parents[1]
if str(TEMPLATE) not in sys.path:
    sys.path.insert(0, str(TEMPLATE))

from src.config import load_character_registry, load_style, verify_character_assets
from src.paths import SERIES_ROOT, TEMPLATES_ROOT, raw_script_path, raw_voiceover_path


class StructureTests(unittest.TestCase):
    def test_existing_series_contract(self) -> None:
        root = SERIES_ROOT / "dhundh-ki-pukaar"
        for relative in [
            "style.json",
            "fonts",
            "shared",
            "characters.md",
            "characters.json",
            "locations.md",
            "story-so-far.md",
            "raw/ep01.txt",
            "raw/ep01.mp3",
            "episodes/ep01/assets",
            "episodes/ep01/generated",
        ]:
            self.assertTrue((root / relative).exists(), relative)
        style = load_style("dhundh-ki-pukaar")
        self.assertEqual(style["resolution"]["fps"], 30)
        self.assertEqual(style["resolution"]["width"], 1920)
        self.assertEqual(style["resolution"]["height"], 1080)
        self.assertEqual(style["layout"]["orientation"], "landscape")
        self.assertEqual(style["layout"]["confirmation_status"], "confirmed")
        self.assertEqual(raw_script_path("dhundh-ki-pukaar", "ep01").name, "ep01.txt")
        self.assertEqual(raw_voiceover_path("dhundh-ki-pukaar", "ep01").name, "ep01.mp3")
        registry = load_character_registry("dhundh-ki-pukaar")
        ids = {entry["id"] for entry in registry["characters"]}
        self.assertTrue({"aarav", "mina-mashi", "kancha-kaka", "pemba"}.issubset(ids))
        self.assertEqual(verify_character_assets("dhundh-ki-pukaar"), [])

    def test_base_template(self) -> None:
        base = TEMPLATES_ROOT / "base"
        for relative in [
            "style.json",
            "fonts/Nunito-Bold.ttf",
            "fonts/Lato-Black.ttf",
            "fonts/Lato-Bold.ttf",
            "fonts/bahnschrift.ttf",
            "fonts/Nirmala.ttc",
            "shared/music",
            "shared/sfx",
            "shared/overlays",
            "characters",
            "characters.md",
            "characters.json",
            "locations.md",
            "story-so-far.md",
            "raw",
            "episodes",
        ]:
            self.assertTrue((base / relative).exists(), relative)


if __name__ == "__main__":
    unittest.main()
