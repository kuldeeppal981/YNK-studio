"""Builds the YouTube channel banner: brand/banner.png

Sized 2560x1440, which is what YouTube wants for TV displays. Everything
that must always be readable sits inside the 1235x338 centre box - that
is the only region phones show, and the sides get cropped away.

The character is placed on the same sky-blue ground it was drawn on, so
no cut-out is needed; matting it would eat into the shirt, which is
almost the same blue as its backdrop.

Usage:
    python tools/make_banner.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).parent.parent
OUT = ROOT / "brand" / "banner.png"
SHEET = ROOT / "assets" / "ynk_character.png"

W, H = 2560, 1440
SAFE_W, SAFE_H = 1235, 338          # visible on every device

FONT_BLACK = "C:/Windows/Fonts/ariblk.ttf"
FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"

TITLE = "YOU NEVER KNEW"
TAGLINE = "Horror  •  True Stories  •  Facts  •  History  •  Psychology"

INK = (23, 32, 48)
ACCENT = (255, 196, 61)


def tracked(draw, xy, text, font, fill, tracking=0, centre=False):
    widths = [draw.textlength(c, font=font) for c in text]
    total = sum(widths) + tracking * (len(text) - 1)
    x, y = xy
    if centre:
        x -= total / 2
    for c, w in zip(text, widths):
        draw.text((x, y), c, font=font, fill=fill)
        x += w + tracking
    return total


def sky_background() -> Image.Image:
    """A soft vertical wash sampled from the character sheet itself, so the
    artwork sits on it without a visible seam."""
    sheet = Image.open(SHEET).convert("RGB")
    top = sheet.getpixel((12, 12))
    bottom = sheet.getpixel((12, sheet.height - 12))

    bg = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / H
        bg.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    return bg.resize((W, H))


def place_character(canvas: Image.Image) -> None:
    """One pose, lifted from the sheet with its own ground, dropped on the
    right where desktop and TV show it but phones crop it off."""
    sheet = Image.open(SHEET).convert("RGB")
    pose = sheet.crop((555, 45, 1195, 1015))

    target_h = int(H * 0.74)
    pose = pose.resize((int(pose.width * target_h / pose.height), target_h), Image.LANCZOS)

    # Feather the edges so the pose melts into the wash behind it.
    mask = Image.new("L", pose.size, 0)
    d = ImageDraw.Draw(mask)
    pad = 70
    d.rounded_rectangle([pad, pad, pose.width - pad, pose.height - pad], radius=90, fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(pad // 2))

    canvas.paste(pose, (int(W * 0.72), H - pose.height - int(H * 0.04)), mask)


def main() -> None:
    OUT.parent.mkdir(exist_ok=True)
    canvas = sky_background()
    place_character(canvas)

    d = ImageDraw.Draw(canvas)
    cx = W // 2
    safe_top = (H - SAFE_H) // 2

    # The title is sized down until it fits the safe box with a margin,
    # otherwise phones clip it to "YOU NEVER KNE".
    limit = SAFE_W - 120
    size = 150
    while size > 40:
        f = ImageFont.truetype(FONT_BLACK, size)
        probe = sum(d.textlength(c, font=f) for c in TITLE) + 4 * (len(TITLE) - 1)
        if probe <= limit:
            break
        size -= 2
    title_font = ImageFont.truetype(FONT_BLACK, size)

    tag_size = 46
    while tag_size > 20:
        f = ImageFont.truetype(FONT_BOLD, tag_size)
        probe = sum(d.textlength(c, font=f) for c in TAGLINE) + 2 * (len(TAGLINE) - 1)
        if probe <= limit:
            break
        tag_size -= 2
    tag_font = ImageFont.truetype(FONT_BOLD, tag_size)

    title_w = tracked(d, (cx, safe_top + 70), TITLE, title_font, INK,
                      tracking=4, centre=True)

    rule_y = safe_top + 70 + size + 20
    d.rounded_rectangle([cx - title_w / 2, rule_y, cx + title_w / 2, rule_y + 9],
                        radius=5, fill=ACCENT)

    tracked(d, (cx, rule_y + 34), TAGLINE, tag_font, INK, tracking=2, centre=True)

    canvas.save(OUT)
    print(f"banner -> {OUT}  ({W}x{H})")


if __name__ == "__main__":
    main()
