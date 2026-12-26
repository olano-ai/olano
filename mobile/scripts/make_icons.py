"""Build Olano's native, dashboard and documentation icons from the mobile logo.

Run npm run icons in mobile/ with Pillow and resvg-py installed. The first
1000-unit square of src/assets/logo.svg is the mascot pair. Keep the original
clear space on full-bleed tiles and enlarge the pair slightly for browser tabs.
"""

from __future__ import annotations

import io
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import resvg_py
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
LOGO = ROOT / "src/assets/logo.svg"
RES = ROOT / "android/app/src/main/res"
WEB = ROOT.parent / "olano/dashboard_2.0/public"
DOCS = ROOT.parent / "docs/user-guide/assets"
REELS = ROOT.parent / "demo/reels/assets"
XCASSETS = ROOT / "ios/App/App/Assets.xcassets"
WHITE = (255, 255, 255, 255)
DARK = (27, 27, 31, 255)
DENSITIES = {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}

ART = LOGO.read_text(encoding="utf-8")
SYMBOL = re.search(r'<g id="mark">.*?</g>', ART, flags=re.DOTALL)
if not SYMBOL or 'viewBox="0 0 4400 1000"' not in ART:
    raise ValueError("Expected a square mark at the start of logo.svg")
MARK = SYMBOL.group()


def icon_svg(shape: str | None = "square", fill: float = 1) -> str:
    radius = {"square": 0, "rounded": 215, "circle": 500}
    background = ""
    if shape:
        background = f'<rect width="1000" height="1000" rx="{radius[shape]}" fill="#F9F8F2"/>'
    inset = (1000 - 1000 * fill) / 2
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 1000" role="img" aria-label="Olano AI">
  {background}
  <g transform="translate({inset:g} {inset:g}) scale({fill:g})">
    {MARK}
  </g>
</svg>
"""


def draw_icon(size: int, shape: str | None = "square", fill: float = 1) -> Image.Image:
    png = resvg_py.svg_to_bytes(svg_string=icon_svg(shape, fill), width=size, height=size)
    return Image.open(io.BytesIO(png)).convert("RGBA")


def brand_paths() -> dict[str, str]:
    """The dashboard inlines the mark on first paint, before its server is ready."""
    body, left, right, companion, eye1, eye2 = ET.fromstring(MARK)
    return {
        "body": body.attrib["d"],
        "eyes": left.attrib["d"] + right.attrib["d"],
        "companion": companion.attrib["d"],
        "companionEyes": eye1.attrib["d"] + eye2.attrib["d"],
    }


def notification_icon() -> str:
    # Only the large mascot fits a monochrome status icon. Punch out the eyes.
    paths = brand_paths()
    return f'''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="24dp" android:height="24dp"
    android:viewportWidth="900" android:viewportHeight="900">
    <group android:translateY="-90">
        <path android:fillColor="#FFFFFFFF" android:fillType="evenOdd"
            android:pathData="{paths["body"]}{paths["eyes"]}" />
    </group>
</vector>
'''


def splash(width: int, height: int, icon: int) -> Image.Image:
    image = Image.new("RGBA", (width, height), DARK)
    image.alpha_composite(
        draw_icon(icon, shape="rounded"), ((width - icon) // 2, (height - icon) // 2)
    )
    return image.convert("RGB")


def save(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, optimize=True)
    print(path.relative_to(ROOT.parent))


def android() -> None:
    # 66 dp of the 108 dp adaptive canvas survives every launcher mask; keep
    # the glyph's enclosing circle a little inside it.
    adaptive_fill = 66 / 108 * 0.97
    for name, d in DENSITIES.items():
        legacy = round(48 * d)
        inner = round(44 * d)  # Material keyline: 2 dp clear on each side
        pad = (legacy - inner) // 2
        canvas = Image.new("RGBA", (legacy, legacy), (0, 0, 0, 0))
        canvas.alpha_composite(draw_icon(inner, shape="rounded"), (pad, pad))
        save(canvas, RES / f"mipmap-{name}/ic_launcher.png")
        canvas = Image.new("RGBA", (legacy, legacy), (0, 0, 0, 0))
        canvas.alpha_composite(draw_icon(inner, shape="circle", fill=0.86), (pad, pad))
        save(canvas, RES / f"mipmap-{name}/ic_launcher_round.png")
        save(
            draw_icon(round(108 * d), shape=None, fill=adaptive_fill),
            RES / f"mipmap-{name}/ic_launcher_foreground.png",
        )

        port = (round(320 * d), round(480 * d))
        icon = round(96 * d)
        save(splash(*port, icon), RES / f"drawable-port-{name}/splash.png")
        save(splash(port[1], port[0], icon), RES / f"drawable-land-{name}/splash.png")
    save(splash(480, 320, 96), RES / "drawable/splash.png")


def ios() -> None:
    save(draw_icon(1024).convert("RGB"), XCASSETS / "AppIcon.appiconset/AppIcon-512@2x.png")
    # LaunchScreen.storyboard aspect-fills this square, so the icon lands at
    # roughly 120 pt on a phone in portrait.
    image = splash(2732, 2732, 400)
    for name in ("splash-2732x2732.png", "splash-2732x2732-1.png", "splash-2732x2732-2.png"):
        save(image, XCASSETS / "Splash.imageset" / name)


def write_text(text: str, path: Path) -> None:
    path.write_text(text)
    print(path.relative_to(ROOT.parent))


def web() -> None:
    favicon = icon_svg("rounded", 1.12)
    for directory in (WEB, DOCS):
        write_text(favicon, directory / "favicon.svg")
    write_text(favicon, DOCS / "mark.svg")
    for directory in (WEB, DOCS, REELS):
        write_text(ART, directory / "logo.svg")
    write_text(icon_svg("rounded"), REELS / "logo-mark.svg")
    write_text(json.dumps(brand_paths(), indent=2) + "\n", WEB.parent / "src/ui/brand.json")
    for size in (16, 32):
        save(draw_icon(size, "rounded", 1.12), WEB / f"favicon-{size}.png")
    for size in (192, 512):
        save(draw_icon(size, "rounded"), WEB / f"icon-{size}.png")
    # Maskable icons keep the artwork inside the central 80% diameter circle.
    write_text(icon_svg(fill=0.8), WEB / "icon-maskable.svg")
    save(draw_icon(512, fill=0.8).convert("RGB"), WEB / "icon-maskable-512.png")
    save(draw_icon(180).convert("RGB"), WEB / "apple-touch-icon.png")


if __name__ == "__main__":
    write_text(icon_svg(), ASSETS / "icon.svg")
    write_text(notification_icon(), RES / "drawable/ic_stat_olano.xml")
    android()
    ios()
    web()
