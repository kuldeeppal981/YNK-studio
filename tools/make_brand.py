"""Redraws the channel mark at print resolution.

The supplied logo is a 160px JPEG, which YouTube has to blow up for a
profile picture - hence the mush. The artwork is only type, so it is
rebuilt from fonts instead of upscaled, and comes out sharp at any size.

Outputs into brand/:
    profile.png   800x800  - channel avatar (YouTube crops this to a circle)
    lockup.png    wide     - the horizontal mark, for video watermarking

Usage:
    python tools/make_brand.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).parent.parent
OUT_DIR = ROOT / "brand"

BG = (17, 17, 17)
FG = (255, 255, 255)
DIM = (214, 214, 214)

FONT_BLACK = "C:/Windows/Fonts/ariblk.ttf"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"


def tracked_text(draw, xy, text, font, fill, tracking=0, anchor_centre=False):
    """PIL has no letter-spacing, so glyphs are placed one at a time."""
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x, y = xy
    if anchor_centre:
        x -= total / 2
    for ch, w in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill)
        x += w + tracking
    return total


def build_profile(size: int = 800) -> Path:
    """Avatar art. YouTube renders this as a circle and as small as 48px,
    so the initials carry it and the full name plays a supporting role."""
    img = Image.new("RGB", (size, size), BG)
    d = ImageDraw.Draw(img)
    cx = size / 2

    initials = ImageFont.truetype(FONT_BLACK, int(size * 0.30))
    name = ImageFont.truetype(FONT_BOLD, int(size * 0.064))

    # Sit the lockup slightly above centre so it reads as balanced
    # once the circular crop shaves the corners.
    tracked_text(d, (cx, size * 0.30), "YNK", initials, FG,
                 tracking=int(size * 0.004), anchor_centre=True)

    # Measure the wordmark first so the accent rule matches its width
    # instead of looking like a stray underline beneath the initials.
    name_tracking = int(size * 0.011)
    name_w = sum(d.textlength(ch, font=name) for ch in "YOU NEVER KNEW")
    name_w += name_tracking * (len("YOU NEVER KNEW") - 1)

    rule_y = size * 0.625
    d.rectangle([cx - name_w / 2, rule_y, cx + name_w / 2, rule_y + size * 0.009],
                fill=(255, 212, 71))

    tracked_text(d, (cx, size * 0.675), "YOU NEVER KNEW", name, DIM,
                 tracking=name_tracking, anchor_centre=True)

    path = OUT_DIR / "profile.png"
    img.save(path)
    return path


def build_lockup(height: int = 260) -> Path:
    """The horizontal mark: initials, a divider, then the name stacked."""
    initials = ImageFont.truetype(FONT_BLACK, int(height * 0.62))
    name = ImageFont.truetype(FONT_BOLD, int(height * 0.215))

    pad = int(height * 0.16)
    gap = int(height * 0.20)

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    w_initials = probe.textlength("YNK", font=initials) + 2 * int(height * 0.02)
    w_name = max(probe.textlength("YOU NEVER", font=name),
                 probe.textlength("KNEW", font=name)) + 6 * int(height * 0.045)

    width = int(pad * 2 + w_initials + gap * 2 + w_name)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    y_initials = (height - initials.size) / 2 - height * 0.10
    tracked_text(d, (pad, y_initials), "YNK", initials, FG, tracking=int(height * 0.02))

    divider_x = pad + w_initials + gap
    d.rectangle([divider_x, height * 0.18, divider_x + max(2, height // 90), height * 0.82],
                fill=FG)

    text_x = divider_x + gap
    tracked_text(d, (text_x, height * 0.28), "YOU NEVER", name, FG, tracking=int(height * 0.045))
    tracked_text(d, (text_x, height * 0.55), "KNEW", name, FG, tracking=int(height * 0.045))

    # A plain white mark vanishes over pale footage, so a soft dark halo
    # is baked in - it stays invisible on dark scenes and keeps the mark
    # legible on bright ones.
    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shadow.paste((0, 0, 0, 190), (0, 0), img.split()[-1])
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(height * 0.035)))

    haloed = Image.new("RGBA", img.size, (0, 0, 0, 0))
    haloed.alpha_composite(shadow)
    haloed.alpha_composite(shadow)      # twice, for a touch more weight
    haloed.alpha_composite(img)

    path = OUT_DIR / "lockup.png"
    haloed.save(path)
    return path


def build_profile_lockup(size: int = 800) -> Path:
    """Avatar built from the horizontal lockup instead of a stacked one.

    A wide mark inside a circle has to shrink to clear the curve - the
    diagonal is the limit, not the width - so the initials end up smaller
    than in the stacked version.
    """
    lockup = Image.open(OUT_DIR / "lockup.png")

    # Largest scale where the mark's bounding box still sits inside the
    # circle, with a margin so it doesn't graze the edge.
    ratio = lockup.width / lockup.height
    safe = size * 0.86
    h = safe / ((ratio ** 2 + 1) ** 0.5)
    w = h * ratio
    mark = lockup.resize((int(w), int(h)), Image.LANCZOS)

    img = Image.new("RGB", (size, size), BG)
    img.paste(mark, (int((size - w) / 2), int((size - h) / 2)), mark)

    path = OUT_DIR / "profile_lockup.png"
    img.save(path)
    return path


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    print(f"profile : {build_profile()}")
    print(f"lockup  : {build_lockup()}")
    print(f"profile2: {build_profile_lockup()}")


if __name__ == "__main__":
    main()
