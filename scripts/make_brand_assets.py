#!/usr/bin/env python3
"""make_brand_assets.py - generate a server icon and banner for a Sloga hub.

Sloga takes an uploaded file id for a server's `icon` and `banner`, so a hub needs
two images before it looks finished. This renders them deterministically from one
palette, so re-running reproduces byte-identical art.

    python scripts/make_brand_assets.py --out template

Writes `icon.png` (512x512) and `banner.png` (1200x400).

Design notes, deliberately restrained:
  - one near-black ground, one accent, one ink. No gradients, no glows.
  - the mark is a ring of nodes: a group of separate people in one circle, which is
    what a hub is. It survives being scaled to 32px.
  - the banner is type-led, because a banner is read at a glance and a wordmark
    beats an illustration at that size.
"""

from __future__ import annotations

import argparse
import math
import os

from PIL import Image, ImageDraw, ImageFont

GROUND = (11, 11, 15)
ACCENT = (249, 115, 22)          # Sloga orange
ACCENT_DIM = (58, 36, 22)
INK = (242, 237, 228)
MUTED = (138, 131, 120)

SERIF_BOLD = "georgiab.ttf"
SERIF = "georgia.ttf"
SANS = "arial.ttf"


def font(name: str, size: int) -> ImageFont.FreeTypeFont:
    for directory in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype",
                      "/Library/Fonts", "/System/Library/Fonts"):
        path = os.path.join(directory, name)
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def node_ring(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float,
              dots: int, dot: float, ring: bool = True) -> None:
    points = []
    for index in range(dots):
        angle = -math.pi / 2 + index * (2 * math.pi / dots)
        points.append((cx + math.cos(angle) * radius, cy + math.sin(angle) * radius))

    if ring:
        for index, start in enumerate(points):
            end = points[(index + 1) % len(points)]
            draw.line([start, end], fill=ACCENT_DIM, width=max(2, int(dot / 3)))

    for x, y in points:
        draw.ellipse([x - dot, y - dot, x + dot, y + dot], fill=ACCENT)


def tracked_text(draw: ImageDraw.ImageDraw, xy, text: str, face, fill,
                 tracking: float) -> float:
    """Draw text with letter-spacing (PIL has none) and return the end x."""
    x, y = xy
    for character in text:
        draw.text((x, y), character, font=face, fill=fill)
        x += draw.textlength(character, font=face) + tracking
    return x


def make_icon(path: str) -> None:
    size = 512
    image = Image.new("RGB", (size, size), GROUND)
    draw = ImageDraw.Draw(image)
    node_ring(draw, size / 2, size / 2, radius=size * 0.28, dots=8,
              dot=size * 0.033)
    draw.ellipse([size / 2 - 5, size / 2 - 5, size / 2 + 5, size / 2 + 5], fill=INK)
    image.save(path, optimize=True)


def make_banner(path: str) -> None:
    # 4:1. The client renders a banner as a short strip with background-size: cover,
    # so anything narrower than this loses its top and bottom to the crop, and a
    # wordmark placed near an edge disappears on narrow sidebars. 1600x400 with a
    # 140px inset keeps the mark and the type inside the safe area at every width.
    width, height = 1600, 400
    image = Image.new("RGB", (width, height), GROUND)
    draw = ImageDraw.Draw(image)

    # the same mark as the icon, anchored right
    node_ring(draw, width - 260, height / 2, radius=100, dots=8, dot=11)

    # wordmark
    headline = font(SERIF_BOLD, 104)
    draw.text((140, 118), "AI HUB", font=headline, fill=INK)

    # a single hairline rule in the accent, not a gradient bar
    draw.rectangle([144, 248, 144 + 96, 251], fill=ACCENT)

    subtitle = font(SANS, 23)
    x = 144
    for index, word in enumerate(("TALK", "SHARE", "BUILD")):
        if index:
            x += 26
        x = tracked_text(draw, (x, 282), word, subtitle, MUTED, 5.5)

    image.save(path, optimize=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render hub icon and banner.")
    ap.add_argument("--out", default="template", help="directory to write into")
    args = ap.parse_args(argv)

    os.makedirs(args.out, exist_ok=True)
    icon = os.path.join(args.out, "icon.png")
    banner = os.path.join(args.out, "banner.png")
    make_icon(icon)
    make_banner(banner)
    print(f"wrote {icon} and {banner}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
