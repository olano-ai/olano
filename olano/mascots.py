"""The mascot: the face an agent wears when nobody gave it a picture.

A flat, slightly tilted shape with two capsule eyes, drawn as SVG from nothing
but a shape and a colour. ``spark`` and ``flower`` are traced from Olano's own
brand mascots; the other shapes are drawn to match them.

The picture's address carries everything it is made of
(``/api/mascots/<shape>?color=<hex>&v=<renderer>``), so it is the same bytes for
good and can be cached like a stamped avatar, and every surface that already
draws an ``avatar_url`` (the dashboard, the phone app, versions of either that
predate mascots) shows it with no code of its own.

Two rules for the drawings. Each one stays inside the circle inscribed in its
100 x 100 box, because most surfaces crop a face to a circle. And a change to
what a shape and a colour look like bumps ``RENDER_VERSION``, or browsers keep
the old drawing for a year.
"""

from __future__ import annotations

import hashlib
import random
import re
from typing import Any

RENDER_VERSION = 1

_INK = "#161613"
_CREAM = "#f9f8f2"

# The suggested colours: the two brand colours first. Any #rrggbb is accepted.
MASCOT_COLORS: tuple[str, ...] = (
    "#ff5829",  # Olano orange
    _INK,
    "#ffc02e",
    "#2fb36d",
    "#7fdcc0",
    "#58b7ff",
    "#3366ff",
    "#8a63f4",
    "#c9a7ff",
    "#ff7ab6",
    "#e63946",
    "#e5c99a",
)

# shape -> (outline path, the eyes as (x1, y1, x2, y2) strokes)
_Eye = tuple[float, float, float, float]
_DRAWINGS: dict[str, tuple[str, tuple[_Eye, _Eye]]] = {
    "star": (
        (
            "M46 8.5 C51.7 1.1 58.6 1.9 62.6 10.3L66.9 19.3 C69.1 24 74.3 28.7 79.2 30.4L88.7 "
            "33.8 C97.5 36.8 98.9 43.7 92.2 50L84.9 56.9 C81.1 60.5 78.2 66.9 78.1 72.1L77.9 82.1 "
            "C77.7 91.4 71.6 94.9 63.5 90.5L54.7 85.6 C50.1 83.1 43.1 82.4 38.1 83.9L28.5 86.8 "
            "C19.6 89.4 14.4 84.8 16.2 75.6L18 65.8 C19 60.7 17.5 53.8 14.6 49.5L8.9 41.3 C3.6 "
            "33.7 6.4 27.3 15.6 26.1L25.6 24.8 C30.8 24.1 36.8 20.6 40 16.5Z"
        ),
        ((45.2, 44.6, 43.0, 55.0), (57.4, 47.2, 55.2, 57.6)),
    ),
    "circle": (
        (
            "M50 4 C75.4 4 96 24.6 96 50 C96 75.4 75.4 96 50 96 C24.6 96 4 75.4 4 50 C4 24.6 24.6 "
            "4 50 4Z"
        ),
        ((38.4, 40.6, 40.4, 51.6), (51.2, 38.3, 53.2, 49.3)),
    ),
    "square": (
        (
            "M61.4 9 C75.2 7.5 86.3 16.5 87.8 30.3L91 61.4 C92.5 75.2 83.5 86.3 69.7 87.8L38.6 91 "
            "C24.8 92.5 13.7 83.5 12.2 69.7L9 38.6 C7.5 24.8 16.5 13.7 30.3 12.2Z"
        ),
        ((47.6, 40.4, 45.4, 51.6), (60.4, 42.9, 58.2, 54.1)),
    ),
    "triangle": (
        (
            "M28.4 23.6 C36.5 4.4 51.5 2.5 64.1 19.2L85.4 47.5 C98 64.1 92.1 78.1 71.3 80.6L36.2 "
            "84.9 C15.5 87.5 6.4 75.4 14.6 56.2Z"
        ),
        ((39.6, 50.4, 41.4, 60.8), (52.0, 48.3, 53.8, 58.7)),
    ),
    "flower": (
        (
            "M10.7 50.6 C12.2 49.1 14.6 48 15.5 46.3 C16.4 44.6 16.8 42.3 16.4 40.4 C16 38.5 14.1 "
            "36.7 13.4 34.7 C12.7 32.7 12.1 30.5 12.2 28.4 C12.3 26.3 12.9 24.1 13.9 22.2 C14.9 "
            "20.3 16.5 18.7 18 17.2 C19.5 15.7 21.2 14.3 23.1 13.3 C25 12.3 27.1 11.3 29.1 11.1 "
            "C31.2 10.9 33.4 11.4 35.4 12.1 C37.4 12.8 39.1 14.5 41.1 15.2 C43.1 15.9 45.4 16.9 "
            "47.2 16.3 C49 15.8 50.3 13.4 51.9 11.9 C53.5 10.4 54.9 8.7 56.7 7.6 C58.5 6.5 60.7 "
            "5.8 62.8 5.6 C64.9 5.4 67.2 5.7 69.2 6.3 C71.2 6.9 73.2 7.8 75 9 C76.8 10.2 78.5 "
            "11.7 79.7 13.4 C80.9 15.1 82 17.2 82.4 19.2 C82.8 21.2 82.4 23.5 82.1 25.6 C81.8 "
            "27.7 80.6 29.9 80.6 31.9 C80.6 33.9 81 36.2 82.2 37.7 C83.4 39.2 86.1 39.5 88 40.6 "
            "C89.9 41.7 91.9 42.7 93.4 44.2 C94.9 45.7 96.1 47.5 96.8 49.5 C97.5 51.5 97.7 53.8 "
            "97.6 55.9 C97.5 58 97.1 60.2 96.4 62.2 C95.7 64.2 94.8 66.3 93.4 67.9 C92.1 69.5 "
            "90.2 70.9 88.3 71.8 C86.4 72.7 84.1 72.9 82 73.2 C79.9 73.5 77.3 72.9 75.6 73.7 "
            "C73.9 74.5 72.4 76.4 71.6 78.2 C70.8 80 71.2 82.5 70.5 84.5 C69.8 86.5 68.9 88.7 "
            "67.5 90.2 C66.1 91.8 64.1 92.9 62.2 93.8 C60.3 94.7 58.1 95.2 56 95.5 C53.9 95.8 "
            "51.6 95.9 49.5 95.6 C47.4 95.3 45.2 94.6 43.5 93.5 C41.8 92.4 40.2 90.7 39 88.9 "
            "C37.8 87.2 37.6 84.6 36.4 83 C35.2 81.4 33.5 79.8 31.6 79.3 C29.7 78.8 27.3 80 25.2 "
            "80.2 C23.1 80.4 20.9 80.7 18.8 80.4 C16.7 80.1 14.6 79.4 12.8 78.3 C11.1 77.2 9.5 "
            "75.3 8.3 73.6 C7.1 71.8 6.1 69.8 5.5 67.8 C4.9 65.8 4.3 63.6 4.5 61.5 C4.7 59.4 5.4 "
            "57.2 6.4 55.4 C7.4 53.6 9.2 52.1 10.7 50.6Z"
        ),
        ((47.8, 41.8, 45.0, 53.0), (60.4, 44.9, 57.6, 56.1)),
    ),
    "spark": (
        (
            "M19.4 49.2 C19 47.8 16.6 46.5 15 45.4 C13.4 44.3 11.6 43.5 10 42.4 C8.4 41.3 6.3 "
            "40.1 5.5 38.6 C4.7 37.1 4.3 34.4 5.1 33.1 C5.9 31.8 8.3 31 10.1 30.6 C11.9 30.2 13.9 "
            "30.7 15.9 30.9 C17.9 31.1 19.9 31.8 21.8 31.6 C23.7 31.5 26.2 31.2 27 30 C27.8 28.8 "
            "26.9 26.2 26.6 24.3 C26.3 22.4 25.1 20.5 25.2 18.6 C25.2 16.8 25.7 14.3 26.9 13.2 "
            "C28.1 12.1 30.6 11.5 32.3 11.8 C34 12.1 35.6 13.8 37.1 15 C38.6 16.2 39.8 18.4 41.4 "
            "19 C43 19.6 45.3 19.5 46.6 18.6 C47.9 17.7 48.4 15.2 49.2 13.4 C50 11.7 50.5 9.6 "
            "51.6 8.1 C52.8 6.6 54.5 4.8 56.1 4.6 C57.7 4.4 60.1 5.5 61.2 6.8 C62.3 8.1 62.5 10.4 "
            "62.8 12.3 C63.1 14.2 62.7 16.4 63.1 18.2 C63.5 20 63.9 22.7 65.2 23.4 C66.5 24.1 69 "
            "22.9 70.8 22.3 C72.6 21.7 74.2 20.3 75.9 19.5 C77.7 18.7 79.5 17.4 81.3 17.3 C83.1 "
            "17.2 85.6 17.8 86.6 19 C87.6 20.2 87.6 22.8 87.2 24.5 C86.8 26.2 85.2 27.9 84.1 29.5 "
            "C83 31.1 81.4 32.5 80.5 34.2 C79.6 35.9 78.4 38.1 78.9 39.5 C79.5 40.9 82 41.5 83.8 "
            "42.3 C85.5 43 87.8 43 89.4 44 C91 45 92.8 46.6 93.2 48.2 C93.6 49.8 92.8 52.3 91.7 "
            "53.6 C90.6 54.9 88.3 55.5 86.5 56.2 C84.7 57 82.1 57 80.9 58.1 C79.7 59.2 79.1 61.4 "
            "79.4 63 C79.7 64.6 81.7 66.1 82.8 67.7 C83.9 69.3 85.5 70.8 86.3 72.5 C87.1 74.2 88 "
            "76.5 87.4 78 C86.9 79.5 84.7 81.2 83 81.5 C81.3 81.8 79.2 80.8 77.4 80.1 C75.6 79.4 "
            "73.9 78.2 72.1 77.5 C70.3 76.8 68 75.4 66.6 75.9 C65.2 76.4 64.3 78.8 63.8 80.5 "
            "C63.3 82.2 63.9 84.5 63.5 86.4 C63.1 88.3 62.9 90.7 61.7 91.9 C60.5 93.1 58 94 56.4 "
            "93.7 C54.8 93.4 53.1 91.7 51.9 90.2 C50.7 88.7 50.4 86.6 49.4 84.9 C48.4 83.2 47.4 "
            "80.7 46 80.3 C44.6 79.9 42.5 81.2 41 82.3 C39.5 83.4 38.4 85.4 37.1 86.8 C35.8 88.2 "
            "34.6 90 33 90.9 C31.4 91.8 29.1 92.9 27.6 92.4 C26.1 92 24.5 89.9 24 88.2 C23.5 86.5 "
            "24.4 84.3 24.8 82.4 C25.2 80.5 26.1 78.8 26.6 76.9 C27.1 75 28.3 72.6 27.7 71.2 "
            "C27.1 69.8 24.8 68.9 23 68.5 C21.2 68.1 19.1 69.2 17.2 69 C15.3 68.8 12.9 68.7 11.6 "
            "67.6 C10.3 66.5 9.2 64.1 9.4 62.4 C9.6 60.7 11.3 59 12.6 57.6 C13.9 56.2 16.1 55.5 "
            "17.2 54.1 C18.3 52.7 19.8 50.7 19.4 49.2Z"
        ),
        ((36.7, 43.6, 38.6, 53.3), (49.1, 41.2, 51.0, 50.9)),
    ),
}

MASCOT_SHAPES: tuple[str, ...] = tuple(_DRAWINGS)

_HEX = re.compile(r"#[0-9a-f]{6}")


def normalize_color(value: object) -> str | None:
    """``#rrggbb`` in lower case, or ``None`` when ``value`` is not one."""
    if not isinstance(value, str):
        return None
    text = "#" + value.strip().lstrip("#").lower()
    return text if _HEX.fullmatch(text) else None


def _luminance(color: str) -> float:
    channels = [int(color[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    r, g, b = (c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(a: str, b: str) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def render_svg(shape: str, color: str) -> str:
    """The drawing. ``shape`` and ``color`` must already be valid."""
    outline, eyes = _DRAWINGS[shape]
    eye = _CREAM if _contrast(color, _CREAM) >= _contrast(color, _INK) else _INK
    # A near-black body would vanish on a dark theme; a faint light rim keeps its
    # silhouette there and cannot be seen on a light one.
    rim = f' stroke="{_CREAM}" stroke-opacity=".45"' if _luminance(color) < 0.03 else ""
    marks = "".join(f"M{x1} {y1}L{x2} {y2}" for x1, y1, x2, y2 in eyes)
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 100 100">'
        f'<path fill="{color}"{rim} d="{outline}"/>'
        f'<path stroke="{eye}" stroke-width="6.6" stroke-linecap="round" d="{marks}"/>'
        "</svg>"
    )


def random_mascot() -> dict[str, Any]:
    """The look a new agent starts with."""
    return {"shape": random.choice(MASCOT_SHAPES), "color": random.choice(MASCOT_COLORS)}


def resolve_mascot(name: str, block: object) -> dict[str, Any]:
    """The look in effect for an agent: ``{enabled, shape, color}``.

    ``block`` is the raw ``agent.json5 -> mascot`` value. What it leaves out is
    picked from the agent's name, so an agent created before mascots existed has
    a stable face with nothing to migrate. Never raises: the roster reads files
    that have not been validated.
    """
    raw = block if isinstance(block, dict) else {}
    digest = hashlib.sha256(name.encode()).digest()
    shape = raw.get("shape")
    return {
        "enabled": raw.get("enabled") is not False,
        "shape": shape
        if isinstance(shape, str) and shape in _DRAWINGS
        else MASCOT_SHAPES[digest[0] % len(MASCOT_SHAPES)],
        "color": normalize_color(raw.get("color")) or MASCOT_COLORS[digest[1] % len(MASCOT_COLORS)],
    }


def mascot_url(name: str, block: object) -> str | None:
    """The address of an agent's mascot, or ``None`` when it is switched off."""
    look = resolve_mascot(name, block)
    if not look["enabled"]:
        return None
    return f"/api/mascots/{look['shape']}?color={look['color'][1:]}&v={RENDER_VERSION}"
