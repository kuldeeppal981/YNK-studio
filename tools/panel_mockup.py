"""Mock-up of the "panel" layout: artwork in a square window, a hook
title held above it for the whole video, and captions in the band below.

The point of the layout is that the hook never leaves the screen and the
captions never sit on top of the picture.

Usage:
    python tools/panel_mockup.py <source image> "TITLE LINE 1" "LINE 2" "caption"
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).parent.parent
W, H = 1080, 1920

# The three horizontal bands. The art window is close to square, which is
# what makes the format read as a framed panel rather than a cropped video.
TITLE_H = 360
ART_H = 1120
CAPTION_H = H - TITLE_H - ART_H

BG = (12, 12, 14)
FG = (255, 255, 255)
ACCENT = (255, 196, 61)          # same yellow as the channel mark

FONT_BOLD = "C:/Windows/Fonts/segoeuib.ttf"
FONT_HI = "C:/Windows/Fonts/Nirmala.ttc"


def fit_line(draw, text, font_path, max_w, start):
    """Shrink until the line fits the frame rather than running off it."""
    size = start
    while size > 20:
        f = ImageFont.truetype(font_path, size)
        if draw.textlength(text, font=f) <= max_w:
            return f
        size -= 2
    return ImageFont.truetype(font_path, 20)


def build(src: Path, line1: str, line2: str, caption: str, out: Path) -> Path:
    canvas = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(canvas)

    # artwork, cropped to fill the square window
    art = Image.open(src).convert("RGB")
    scale = max(W / art.width, ART_H / art.height)
    art = art.resize((int(art.width * scale), int(art.height * scale)), Image.LANCZOS)
    left = (art.width - W) // 2
    top = (art.height - ART_H) // 2
    canvas.paste(art.crop((left, top, left + W, top + ART_H)), (0, TITLE_H))

    # title: second line carries the accent colour, as the hook's payoff
    margin = 70
    f1 = fit_line(d, line1, FONT_HI, W - margin * 2, 82)
    f2 = fit_line(d, line2, FONT_HI, W - margin * 2, 82)
    y = TITLE_H - 40 - f1.size - f2.size - 24
    d.text(((W - d.textlength(line1, font=f1)) / 2, y), line1, font=f1, fill=FG)
    d.text(((W - d.textlength(line2, font=f2)) / 2, y + f1.size + 18),
           line2, font=f2, fill=ACCENT)

    # caption sits in its own band, never over the picture
    fc = fit_line(d, caption, FONT_HI, W - margin * 2, 58)
    cy = TITLE_H + ART_H + (CAPTION_H - fc.size) / 2 - 10
    d.text(((W - d.textlength(caption, font=fc)) / 2, cy), caption, font=fc, fill=FG)

    # channel mark, bottom right of the art window
    mark = Image.open(ROOT / "brand" / "lockup.png")
    mark = mark.resize((190, int(190 * mark.height / mark.width)), Image.LANCZOS)
    canvas.paste(mark, (W - mark.width - 30, TITLE_H + ART_H - mark.height - 24), mark)

    canvas.save(out)
    return out


def main() -> None:
    a = sys.argv[1:]
    if len(a) < 4:
        raise SystemExit(__doc__)
    print(build(Path(a[0]), a[1], a[2], a[3], ROOT / "cache" / "panel_mockup.png"))


if __name__ == "__main__":
    main()
