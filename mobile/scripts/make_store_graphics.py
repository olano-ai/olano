"""The two Google Play listing graphics, drawn from the same icon code as the
app (scripts/make_icons.py), into mobile/store/graphics/:

  play-icon-512.png              512 x 512, full bleed (Play rounds the corners)
  play-feature-1024x500.png      1024 x 500, opaque: icon, name, subtitle

Play crops the feature graphic on some surfaces, so everything sits inside the
middle 70 % (LISTING.md). The text uses Inter, the olano.ai site's font; pass
`--font-dir` where Inter's .otf files live if they are not in the default.

    python3 scripts/make_store_graphics.py [--font-dir /usr/share/fonts/opentype/inter]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_icons import DARK, WHITE, draw_icon, save  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "store" / "graphics"
SUBTITLE = "Your AI agents, in your pocket"  # LISTING.md, App Store subtitle
MUTED = (174, 174, 182, 255)


def feature_graphic(font_dir: Path) -> Image.Image:
    width, height = 1024, 500
    image = Image.new("RGBA", (width, height), DARK)
    icon_size = 168
    name_font = ImageFont.truetype(str(font_dir / "Inter-SemiBold.otf"), 96)
    sub_font = ImageFont.truetype(str(font_dir / "Inter-Regular.otf"), 34)
    draw = ImageDraw.Draw(image)

    name_box = draw.textbbox((0, 0), "Olano", font=name_font)
    sub_box = draw.textbbox((0, 0), SUBTITLE, font=sub_font)
    text_w = max(name_box[2] - name_box[0], sub_box[2] - sub_box[0])
    gap = 44
    left = (width - (icon_size + gap + text_w)) // 2
    top = (height - icon_size) // 2

    image.alpha_composite(draw_icon(icon_size, shape="rounded"), (left, top))
    text_left = left + icon_size + gap
    name_h = name_box[3] - name_box[1]
    sub_h = sub_box[3] - sub_box[1]
    block = name_h + 22 + sub_h
    y = (height - block) // 2
    draw.text((text_left - name_box[0], y - name_box[1]), "Olano", font=name_font, fill=WHITE)
    draw.text((text_left - sub_box[0], y + name_h + 22 - sub_box[1]), SUBTITLE, font=sub_font, fill=MUTED)

    # Inside Play's safe area: the middle 70 % on both axes.
    used_right = text_left + text_w
    assert left >= width * 0.15 and used_right <= width * 0.85, (left, used_right)
    return image.convert("RGB")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font-dir", type=Path, default=Path("/usr/share/fonts/opentype/inter"))
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    # Full bleed and opaque: Play applies its own rounded mask (like the App Store icon).
    save(draw_icon(512).convert("RGB"), OUT / "play-icon-512.png")
    save(feature_graphic(args.font_dir), OUT / "play-feature-1024x500.png")


if __name__ == "__main__":
    main()
