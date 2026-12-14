"""Builds the channel sign-off clip: assets/outro.mp4

The channel name and call-to-action are drawn by ffmpeg rather than by
the video model, because Veo mangles lettering. Flow only has to supply
the moving background - and if it hasn't, a clean animated one is
generated instead so an outro always exists.

A Flow clip keeps its own soundtrack, so a Hindi sign-off recorded by
Veo survives into the final video.

Usage:
    python tools/make_outro.py                      # generated background
    python tools/make_outro.py path/to/flow.mp4     # Flow clip behind it
    python tools/make_outro.py path/to/flow.mp4 --plain   # no text overlay
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
OUT = ROOT / "assets" / "outro.mp4"

W, H, FPS = 1080, 1920, 30
DURATION = 4.0

CHANNEL = "YOU NEVER KNEW"
TAGLINE = "aur bhi bahut kuch"
CTA = "LIKE   SUBSCRIBE   SHARE"

# ffmpeg needs the drive colon escaped inside a filter argument.
FONT_BLACK = "C\\:/Windows/Fonts/ariblk.ttf"
FONT_BOLD = "C\\:/Windows/Fonts/segoeuib.ttf"


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:\n" + " ".join(cmd) + "\n\n" + r.stderr[-2500:])


def overlay_layers() -> str:
    """Branding for a Flow clip that already animates the like/bell/share
    icons - only the channel name and slogan are missing, and they sit low
    so the character and icons stay clear."""
    name_a = "if(lt(t,0.40),0,min((t-0.40)/0.40,1))"
    slogan_a = "if(lt(t,0.90),0,min((t-0.90)/0.40,1))"
    name_y = "(h-430)+24*(1-min(max((t-0.40)/0.5,0),1))"

    return ",".join([
        f"drawtext=fontfile='{FONT_BLACK}':text='{CHANNEL}':"
        f"fontcolor=white:fontsize=92:x=(w-text_w)/2:y='{name_y}':"
        f"alpha='{name_a}':borderw=9:bordercolor=0x1A1A1AEE",

        f"drawtext=fontfile='{FONT_BOLD}':text='{TAGLINE}':"
        f"fontcolor=0xFFF3C4:fontsize=48:x=(w-text_w)/2:y=h-320:"
        f"alpha='{slogan_a}':borderw=6:bordercolor=0x1A1A1AEE",
    ])


def text_layers() -> str:
    """Three staggered fades, so the name lands before the buttons do."""
    # alpha ramps: name at 0.15s, tagline at 0.6s, cta at 1.0s
    name_a = "if(lt(t,0.15),0,min((t-0.15)/0.35,1))"
    tag_a = "if(lt(t,0.60),0,min((t-0.60)/0.35,1))"
    cta_a = "if(lt(t,1.00),0,min((t-1.00)/0.35,1))"

    # the name drifts up a little as it appears
    name_y = "(h/2-210)+30*(1-min(max((t-0.15)/0.45,0),1))"

    # Every expression with a comma in it has to be quoted, or ffmpeg
    # reads the comma as the end of the filter.
    layers = [
        # channel name
        f"drawtext=fontfile='{FONT_BLACK}':text='{CHANNEL}':"
        f"fontcolor=white:fontsize=104:x=(w-text_w)/2:y='{name_y}':"
        f"alpha='{name_a}':borderw=6:bordercolor=0x000000AA",

        # a thin accent rule under the name
        # tagline
        f"drawtext=fontfile='{FONT_BOLD}':text='{TAGLINE}':"
        f"fontcolor=0xFFD447:fontsize=52:x=(w-text_w)/2:y=h/2-20:"
        f"alpha='{tag_a}'",

        # call to action
        f"drawtext=fontfile='{FONT_BOLD}':text='{CTA}':"
        f"fontcolor=white:fontsize=46:x=(w-text_w)/2:y=h/2+140:"
        f"alpha='{cta_a}':borderw=4:bordercolor=0x000000AA",
    ]
    return ",".join(layers)


def generated_background() -> list[str]:
    """A flat dark panel; the vignette in the filter chain supplies the
    centre glow. Deliberately plain so the lettering carries the frame."""
    return [
        "-f", "lavfi", "-i",
        f"color=c=0x16213A:s={W}x{H}:d={DURATION}:r={FPS}",
    ]


def build(flow_clip: Path | None, plain: bool = False) -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if plain:
        text = "null"
    else:
        text = overlay_layers() if flow_clip else text_layers()

    if flow_clip:
        vf = (
            # Flow stamps a "Veo" mark into the bottom-right corner, so
            # that strip is shaved off before the clip is scaled up.
            "crop=iw:ih*0.89:0:0,"   # Veo mark plus its sparkle glyph
            f"scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},fps={FPS},"
            f"{text},format=yuv420p"
        )
        cmd = [
            "ffmpeg", "-y", "-i", str(flow_clip),
            "-vf", vf,
            "-c:a", "aac", "-b:a", "192k",
        ]
    else:
        cmd = [
            "ffmpeg", "-y", *generated_background(),
            "-vf", f"vignette=PI/4,{text},format=yuv420p",
            "-t", str(DURATION),
        ]

    cmd += [
        "-r", str(FPS),
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        str(OUT),
    ]
    _run(cmd)
    return OUT


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    plain = "--plain" in sys.argv
    clip = Path(args[0]) if args else None
    if clip and not clip.exists():
        raise SystemExit(f"Clip nahi mili: {clip}")
    path = build(clip, plain)
    print(f"Outro ban gaya -> {path}")
    print("Ab har video ke end me apne aap lagegi.")


if __name__ == "__main__":
    main()
