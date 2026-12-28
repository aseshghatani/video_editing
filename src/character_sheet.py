from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from .config import load_character_registry
from .paths import TemplateError, series_dir


def build_character_sheet(series: str) -> Path:
    root = series_dir(series)
    registry = load_character_registry(series)
    font_path = root / "fonts" / "Lato-Black.ttf"
    small_path = root / "fonts" / "Lato-Bold.ttf"
    font = ImageFont.truetype(str(font_path), 28) if font_path.exists() else ImageFont.load_default()
    small = ImageFont.truetype(str(small_path), 21) if small_path.exists() else ImageFont.load_default()

    tile_w, tile_h = 360, 640
    image_h = 560
    label_h = 80
    cols = 4
    tiles: list[dict[str, Any]] = []
    for entry in registry.get("characters", []):
        refs = entry.get("references", [])
        char_dir = root / entry.get("reference_dir", f"characters/{entry['id']}")
        if refs:
            for ref in refs:
                tiles.append(
                    {
                        "title": f"{entry['display_name']} — {Path(ref).stem}",
                        "subtitle": f"{entry['id']} | {entry['visual_status']}",
                        "path": char_dir / ref,
                        "approved": True,
                    }
                )
        else:
            tiles.append(
                {
                    "title": entry["display_name"],
                    "subtitle": f"{entry['id']} | {entry['visual_status']} | NO APPROVED IMAGE",
                    "path": None,
                    "approved": False,
                }
            )

    rows = math.ceil(len(tiles) / cols)
    sheet = Image.new("RGB", (cols * tile_w, rows * (image_h + label_h)), (10, 12, 18))
    draw = ImageDraw.Draw(sheet)
    for index, tile in enumerate(tiles):
        col, row = index % cols, index // cols
        x, y = col * tile_w, row * (image_h + label_h)
        draw.rectangle([x + 6, y + 6, x + tile_w - 6, y + image_h + label_h - 6], outline=(48, 57, 69), width=2)
        if tile["path"] and Path(tile["path"]).exists():
            img = Image.open(tile["path"]).convert("RGB")
            img.thumbnail((tile_w - 16, image_h - 12), Image.Resampling.LANCZOS)
            px = x + (tile_w - img.width) // 2
            py = y + (image_h - img.height) // 2
            sheet.paste(img, (px, py))
        else:
            draw.rectangle([x + 18, y + 18, x + tile_w - 18, y + image_h - 12], fill=(16, 20, 29), outline=(216, 58, 50), width=3)
            draw.text((x + 34, y + 42), "NO APPROVED IMAGE", font=small, fill=(216, 58, 50))
            draw.text((x + 34, y + 88), "Do not invent a look.", font=small, fill=(207, 204, 196))
        draw.rectangle([x, y + image_h, x + tile_w, y + image_h + label_h], fill=(17, 22, 32))
        draw.text((x + 14, y + image_h + 10), tile["title"][:31], font=font, fill=(247, 244, 238))
        draw.text((x + 14, y + image_h + 46), tile["subtitle"][:44], font=small, fill=(226, 162, 61) if tile["approved"] else (216, 58, 50))

    out = root / "characters" / "character_sheet.jpg"
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, quality=92)
    return out
