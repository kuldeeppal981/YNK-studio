"""Builds a Shorts cover image for a video.

The frame is pulled from the raw scene asset rather than the finished
video, so the burned-in captions don't end up inside the thumbnail.

Usage:
    python tools/make_thumbnail.py <video_id> <beat_no> "BIG LINE" "small line"
    python tools/make_thumbnail.py pratfall_effect 7 "सब हँसे" "फिर ये हुआ"

    --at 2.5   pick a different second within the beat's clip
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
# The cover matches the video's shape: a Short's is vertical, a
# YouTube video's is not.
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080)}
W, H = SIZES["9:16"]

# Nirmala covers Devanagari and Latin, so one font handles Hinglish too.
FONT_HI = "C\\:/Windows/Fonts/Nirmala.ttc"
FONT_LATIN = "C\\:/Windows/Fonts/ariblk.ttf"


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:\n" + " ".join(cmd) + "\n\n" + r.stderr[-2500:])


def source_for_beat(video_id: str, beat_no: int) -> tuple[Path, bool]:
    """The beat's own asset - a Flow clip if there is one, else the still."""
    scenes = ROOT / "cache" / video_id / "scenes"
    stem = f"beat_{beat_no - 1:03d}"
    for suffix in (".mp4", ".mov", ".webm", ".m4v"):
        clip = scenes / f"{stem}{suffix}"
        if clip.exists():
            return clip, True
    still = scenes / f"{stem}.png"
    if still.exists():
        return still, False
    raise SystemExit(f"Beat {beat_no} ka koi asset nahi mila in {scenes}")


def build(video_id: str, beat_no: int, big: str, small: str, at: float,
          image: Path | None = None) -> Path:
    # A cover sometimes has to promise something no beat in the story
    # happens to show - this video is about twins and not one of its
    # thirty shots has a clear pair in it. --image takes a picture made
    # for the cover alone.
    global W, H
    import json as _json
    script_file = ROOT / "queue" / f"{video_id}.json"
    if script_file.exists():
        aspect = _json.loads(script_file.read_text(encoding="utf-8")).get(
            "aspect", "9:16")
        W, H = SIZES.get(aspect, SIZES["9:16"])

    if image is not None:
        src, is_clip, from_flow = image, False, True
    else:
        src, is_clip = source_for_beat(video_id, beat_no)
        from_flow = False
    out = ROOT / "output" / video_id / "thumbnail.png"
    out.parent.mkdir(parents=True, exist_ok=True)

    # Font size shrinks as the headline grows, so long lines still fit.
    scale = H / 1920
    big_size = int((150 if len(big) <= 8 else
                    (120 if len(big) <= 14 else 96)) * (0.95 if H < W else 1))

    # A stack of thinning bands fakes a gradient - a single box leaves a
    # hard line across the artwork.
    bands, top_alpha, fade_to = 14, 0.55, int(700 * scale * (1.6 if H < W else 1))
    layers = [
        f"drawbox=x=0:y={int(i * fade_to / bands)}:w=iw:"
        f"h={int(fade_to / bands) + 1}:"
        f"color=0x000000@{top_alpha * (1 - i / bands):.3f}:t=fill"
        for i in range(bands)
    ]
    layers += [
        f"drawtext=fontfile='{FONT_HI}':text='{big}':"
        f"fontcolor=0xFFD447:fontsize={big_size}:"
        f"x=(w-text_w)/2:y={int(110 * scale * (1.4 if H < W else 1))}:"
        f"borderw=14:bordercolor=0x111111",
    ]
    if small:
        layers.append(
            f"drawtext=fontfile='{FONT_HI}':text='{small}':"
            f"fontcolor=white:fontsize=72:"
            f"x=(w-text_w)/2:y={int(110 * scale * (1.4 if H < W else 1))}"
            f"+{big_size}+30:borderw=10:bordercolor=0x111111"
        )

    vf = (
        # Flow's corner mark would otherwise sit in the thumbnail too
        ("crop=iw:ih*0.93:0:0," if is_clip else "")
        # A Flow still carries its sparkle mark in the bottom corner.
        + ("crop=iw:ih*0.91:0:0," if from_flow else "")
        # Gemini sometimes letterboxes its output with flat bars. The video
        # never shows them because the Ken Burns zoom crops past them, so
        # the thumbnail takes the same bite out of the edges.
        + ("" if from_flow else "crop=iw*0.88:ih*0.88,")
        + f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
        + f"crop={W}:{H},"
        + ",".join(layers)
    )

    cmd = ["ffmpeg", "-y"]
    if is_clip:
        cmd += ["-ss", str(at)]
    cmd += ["-i", str(src), "-frames:v", "1", "-update", "1", "-vf", vf, str(out)]
    _run(cmd)
    return out


def main() -> None:
    # A flag's value is not a positional argument. Filtering on the
    # leading dashes alone left "--image <path>" dropping its path into
    # the headline slots.
    argv = sys.argv[1:]
    at, image, args = 2.0, None, []
    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--at":
            at = float(argv[i + 1]); i += 2
        elif token == "--image":
            image = Path(argv[i + 1]); i += 2
        elif token.startswith("--"):
            i += 1
        else:
            args.append(token); i += 1

    if len(args) < 3:
        raise SystemExit(__doc__)

    video_id, beat_no, big = args[0], int(args[1]), args[2]
    small = args[3] if len(args) > 3 else ""
    path = build(video_id, beat_no, big, small, at, image=image)
    print(f"Thumbnail ban gaya -> {path}")


if __name__ == "__main__":
    main()
