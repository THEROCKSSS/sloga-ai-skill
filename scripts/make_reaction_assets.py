#!/usr/bin/env python3
"""make_reaction_assets.py - original reaction stickers and soundboard sounds.

Everything here is generated from scratch: shapes drawn in code, audio synthesised
from sine/square/noise. Nothing is copied from a meme pack, so the set is safe to
publish and free to redistribute. That is deliberate — the popular "meme" packs on
emoji.gg are unlicensed third-party art.

    python scripts/make_reaction_assets.py --out template

Writes template/stickers/*.png (512x512, transparent) and template/sounds/*.wav
(44.1 kHz mono, under 2 s each so they are usable on any soundboard).
"""

from __future__ import annotations

import argparse
import math
import os
import struct
import wave

from PIL import Image, ImageDraw, ImageFilter

INK = (20, 16, 12, 255)
CREAM = (242, 237, 228, 255)
ORANGE = (249, 115, 22, 255)
BRIGHT = (250, 204, 21, 255)
MUTED = (110, 100, 90, 255)

SS = 1024          # supersample canvas
OUT = 512
STROKE = 26


# ---------------------------------------------------------------------------
# drawing helpers
# ---------------------------------------------------------------------------


def disc(draw, cx, cy, r, fill, outline=INK, width=STROKE):
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=outline,
                 width=width)


def arc_smile(draw, cx, cy, r, depth, width=STROKE, colour=INK, up=False):
    box = [cx - r, cy - r, cx + r, cy + r]
    start, end = (200, 340) if up else (20, 160)
    draw.arc(box, start=start, end=end, fill=colour, width=width)


def open_mouth(draw, cx, cy, w, h):
    draw.ellipse([cx - w, cy - h, cx + w, cy + h], fill=INK)
    draw.ellipse([cx - w * 0.55, cy + h * 0.05, cx + w * 0.55, cy + h * 1.05],
                 fill=(220, 90, 90, 255))


def sticker_hype(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    disc(d, c, c + 20, SS * 0.40, CREAM)
    # closed happy eyes
    arc_smile(d, c - 105, c - 55, 62, 0, width=24, up=True)
    arc_smile(d, c + 105, c - 55, 62, 0, width=24, up=True)
    open_mouth(d, c, c + 90, 110, 62)
    # cheeks
    d.ellipse([c - 235, c + 10, c - 155, c + 70], fill=(249, 150, 120, 110))
    d.ellipse([c + 155, c + 10, c + 235, c + 70], fill=(249, 150, 120, 110))
    # sparkle
    star = [(c + 300, c - 250), (c + 320, c - 180), (c + 390, c - 160),
            (c + 320, c - 140), (c + 300, c - 70), (c + 280, c - 140),
            (c + 210, c - 160), (c + 280, c - 180)]
    d.polygon(star, fill=BRIGHT, outline=INK)
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


def sticker_bruh(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    disc(d, c, c + 20, SS * 0.40, CREAM)
    # half-lidded eyes: two equal flat bars, no brow (a brow at this size collided
    # with the right eye and read as a stray equals sign)
    d.rectangle([c - 170, c - 75, c - 55, c - 51], fill=INK)
    d.rectangle([c + 55, c - 75, c + 170, c - 51], fill=INK)
    # dead-straight mouth
    d.rectangle([c - 110, c + 100, c + 110, c + 124], fill=INK)
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


def sticker_dead(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    disc(d, c, c + 20, SS * 0.40, CREAM)
    for sign in (-1, 1):
        x = c + sign * 105
        d.line([x - 55, c - 120, x + 55, c - 10], fill=INK, width=24)
        d.line([x - 55, c - 10, x + 55, c - 120], fill=INK, width=24)
    # small flat mouth
    d.ellipse([c - 45, c + 90, c + 45, c + 150], fill=INK)
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


def sticker_thinking(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    disc(d, c, c + 40, SS * 0.38, CREAM)
    # look up and to the side
    d.ellipse([c - 150, c - 115, c - 70, c - 35], fill=INK)
    d.ellipse([c + 60, c - 115, c + 140, c - 35], fill=INK)
    # squiggle mouth
    pts = []
    for i in range(41):
        t = i / 40
        pts.append((c - 90 + t * 180, c + 115 + math.sin(t * math.pi * 3) * 14))
    d.line(pts, fill=INK, width=20, joint="curve")
    # thought dots, kept inside the canvas
    for i, r in enumerate((15, 22, 29)):
        cx = c + 195 + i * 52
        cy = c - 250 + i * 40
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=MUTED)
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


def sticker_check(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    disc(d, c, c, SS * 0.42, ORANGE)
    d.line([c - 150, c + 10, c - 40, c + 130, c + 165, c - 130],
           fill=CREAM, width=44, joint="curve")
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


def sticker_cross(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    # cream rim so the disc does not vanish on a dark chat background
    disc(d, c, c, SS * 0.42, INK, outline=CREAM, width=26)
    d.line([c - 135, c - 135, c + 135, c + 135], fill=ORANGE, width=44)
    d.line([c - 135, c + 135, c + 135, c - 135], fill=ORANGE, width=44)
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


def sticker_party(path: str) -> None:
    img = Image.new("RGBA", (SS, SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = SS / 2
    disc(d, c, c, SS * 0.40, CREAM)
    # X eyes shut tight
    for sign in (-1, 1):
        x = c + sign * 105
        d.line([x - 50, c - 110, x + 50, c - 20], fill=INK, width=22)
        d.line([x - 50, c - 20, x + 50, c - 110], fill=INK, width=22)
    open_mouth(d, c, c + 95, 95, 58)
    # confetti, pulled inside the safe area so none of it clips at the edge
    import random
    rng = random.Random(7)
    for _ in range(14):
        x = rng.randint(120, SS - 160)
        y = rng.randint(90, 310)
        w = rng.randint(18, 34)
        h = rng.randint(12, 26)
        colour = rng.choice([ORANGE, BRIGHT, (56, 189, 248, 255), (167, 139, 250, 255)])
        d.rectangle([x, y, x + w, y + h], fill=colour)
    img.resize((OUT, OUT), Image.LANCZOS).save(path)


STICKERS = {
    "hype": sticker_hype,
    "bruh": sticker_bruh,
    "dead": sticker_dead,
    "thinking": sticker_thinking,
    "yes": sticker_check,
    "no": sticker_cross,
    "party": sticker_party,
}


# ---------------------------------------------------------------------------
# audio synthesis
# ---------------------------------------------------------------------------

RATE = 44100


def envelope(t: float, attack: float, decay: float) -> float:
    if t < attack:
        return t / attack
    return math.exp(-(t - attack) / decay)


def write_wav(path: str, samples: list[float]) -> None:
    peak = max(1e-9, max(abs(s) for s in samples))
    scale = 0.85 / peak
    frames = b"".join(
        struct.pack("<h", int(max(-1.0, min(1.0, s * scale)) * 32767)) for s in samples)
    with wave.open(path, "wb") as fh:
        fh.setnchannels(1)
        fh.setsampwidth(2)
        fh.setframerate(RATE)
        fh.writeframes(frames)


def synth(seconds: float, voice) -> list[float]:
    return [voice(i / RATE) for i in range(int(RATE * seconds))]


def s_ding(t):
    return envelope(t, 0.004, 0.28) * (
        math.sin(2 * math.pi * 1180 * t) * 0.7 +
        math.sin(2 * math.pi * 1770 * t) * 0.2 +
        math.sin(2 * math.pi * 2360 * t) * 0.1)


def s_boing(t):
    freq = 420 * math.exp(-t * 3.2) + 90
    wobble = math.sin(2 * math.pi * 14 * t) * 0.25
    return envelope(t, 0.005, 0.5) * math.sin(2 * math.pi * freq * t + wobble)


def s_buzzer(t):
    square = 1.0 if math.sin(2 * math.pi * 120 * t) > 0 else -1.0
    return envelope(t, 0.01, 0.45) * square * 0.5


def s_pop(t):
    return envelope(t, 0.001, 0.05) * math.sin(2 * math.pi * 900 * t) + \
           envelope(t, 0.001, 0.09) * math.sin(2 * math.pi * 180 * t) * 0.6


def s_tada(t):
    # two rising notes, then a shimmer
    a = envelope(t, 0.005, 0.30) * math.sin(2 * math.pi * 784 * t)
    b = 0.0
    if t > 0.13:
        b = envelope(t - 0.13, 0.005, 0.45) * math.sin(2 * math.pi * 1046 * t)
    c = 0.0
    if t > 0.26:
        c = envelope(t - 0.26, 0.005, 0.60) * math.sin(2 * math.pi * 1568 * t) * 0.5
    return a + b + c


def s_whoosh(t):
    import random
    rng = random.Random(int(t * 10000) % 9973)
    noise = rng.uniform(-1, 1)
    return envelope(t, 0.10, 0.22) * noise * 0.55


def s_airhorn(t):
    base = 415.0 + 18.0 * math.sin(2 * math.pi * 5 * t)
    value = 0.0
    for mult, amp in ((1, 0.5), (2, 0.22), (3, 0.14), (4, 0.08)):
        value += amp * (1.0 if math.sin(2 * math.pi * base * mult * t) > 0 else -1.0)
    return envelope(t, 0.02, 0.9) * value * 0.4


def s_sad(t):
    freq = 380 * math.exp(-t * 0.9) + 120
    value = 0.0
    for mult, amp in ((1, 0.6), (2, 0.2), (3, 0.08)):
        value += amp * math.sin(2 * math.pi * freq * mult * t)
    return envelope(t, 0.05, 1.1) * value * 0.5


SOUNDS = {
    "ding": (1.0, s_ding),
    "boing": (1.1, s_boing),
    "buzzer": (0.9, s_buzzer),
    "pop": (0.35, s_pop),
    "tada": (1.6, s_tada),
    "whoosh": (0.9, s_whoosh),
    "airhorn": (1.5, s_airhorn),
    "sad": (1.8, s_sad),
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render reaction stickers and sounds.")
    ap.add_argument("--out", default="template")
    args = ap.parse_args(argv)

    sticker_dir = os.path.join(args.out, "stickers")
    sound_dir = os.path.join(args.out, "sounds")
    os.makedirs(sticker_dir, exist_ok=True)
    os.makedirs(sound_dir, exist_ok=True)

    for name, fn in STICKERS.items():
        path = os.path.join(sticker_dir, f"{name}.png")
        fn(path)
        print(f"sticker {name} -> {os.path.getsize(path)} bytes")

    for name, (seconds, voice) in SOUNDS.items():
        path = os.path.join(sound_dir, f"{name}.wav")
        write_wav(path, synth(seconds, voice))
        print(f"sound   {name} -> {os.path.getsize(path)} bytes")

    # one contact sheet so the set can be judged at a glance
    sheet = Image.new("RGBA", (4 * 260, 2 * 260), (18, 18, 22, 255))
    for index, name in enumerate(STICKERS):
        tile = Image.open(os.path.join(sticker_dir, f"{name}.png")).resize(
            (220, 220), Image.LANCZOS)
        x, y = (index % 4) * 260 + 20, (index // 4) * 260 + 20
        sheet.alpha_composite(tile, (x, y))
    sheet_path = os.path.join(args.out, "stickers-contact-sheet.png")
    sheet.convert("RGB").save(sheet_path)
    print(f"contact sheet -> {sheet_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
