"""Turns a still into a moving shot without an AI video model.

A single slow zoom on every scene is what makes a stills video read as a
slideshow. Four things fix that, and all of them are ffmpeg:

  camera   a path chosen per shot - push in, pull out, pan, drift - so no
           two neighbouring scenes move the same way
  dust     a tiling noise layer scrolled across the frame, and a second
           one scrolled slower, which reads as depth
  flicker  a slow irregular luminance wobble; on a scene lit by a lantern
           or a fire this is what sells the light as a live flame
  grain    moving film grain, because static grain looks like dirt on the
           lens rather than film

Usage:
    python tools/motion.py <still.png> <seconds> <out.mp4> [--path=push]
    python tools/motion.py <still.png> 7.5 out.mp4 --path=pan_l --flicker
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
# Default shape. A 16:9 script overrides both through build().
W, H = 1080, 1920
FPS = 30

# Each path is (start zoom, end zoom, x expression, y expression). The
# expressions run in zoompan, where `on` is the output frame number and
# `zoom` the current zoom - so the centre has to be recomputed per frame
# or the image slides off its own anchor.
CENTRE_X = "iw/2-(iw/zoom/2)"
CENTRE_Y = "ih/2-(ih/zoom/2)"

PATHS = {
    # the workhorses
    "push":    (1.00, 1.18, CENTRE_X, CENTRE_Y),
    "pull":    (1.18, 1.00, CENTRE_X, CENTRE_Y),
    # pans hold the zoom and travel, which reads as a camera move rather
    # than a lens move
    "pan_l":   (1.14, 1.14, f"({CENTRE_X})+(iw*0.06)*(1-on/TOTAL)", CENTRE_Y),
    "pan_r":   (1.14, 1.14, f"({CENTRE_X})-(iw*0.06)*(1-on/TOTAL)", CENTRE_Y),
    "down":    (1.12, 1.12, CENTRE_X, f"({CENTRE_Y})-(ih*0.05)*(1-on/TOTAL)"),
    "up":      (1.12, 1.12, CENTRE_X, f"({CENTRE_Y})+(ih*0.05)*(1-on/TOTAL)"),
    # a push that also travels - good for a shot moving into a space
    "drift":   (1.02, 1.20, f"({CENTRE_X})+(iw*0.04)*(1-on/TOTAL)",
                f"({CENTRE_Y})-(ih*0.03)*(1-on/TOTAL)"),
}


def camera(path: str, frames: int) -> str:
    z0, z1, xe, ye = PATHS[path]
    # linear in `on` so the move never stalls at the end of a long beat
    zoom = f"{z0}+({z1 - z0})*on/{frames}"
    xe = xe.replace("TOTAL", str(frames))
    ye = ye.replace("TOTAL", str(frames))
    return (f"zoompan=z='{zoom}':x='{xe}':y='{ye}'"
            f":d={frames}:s={W}x{H}:fps={FPS}")


def build(still: Path, seconds: float, out: Path, path: str = "push",
          flicker: bool = False, dust: bool = True, grain: bool = True,
          crop_bottom: float = 9.0,
          size: tuple[int, int] | None = None) -> Path:
    global W, H
    if size:
        W, H = size
    frames = max(int(round(seconds * FPS)), 2)

    # Oversample before the move: zoompan samples from the source, so a
    # frame-sized source turns soft the moment it zooms past 1.0.
    # Flow stamps a small sparkle glyph into the bottom corner of every
    # image it makes, so that strip comes off before anything else sees
    # the frame.
    pre = []
    if crop_bottom:
        pre.append(f"crop=iw:ih*{1 - crop_bottom / 100:.4f}:0:0")
    # Cover, then centre-crop. Scaling straight to the target squashes a
    # source whose aspect no longer matches after the strip is removed.
    pre.append(f"scale={W * 2}:{H * 2}:flags=lanczos"
               f":force_original_aspect_ratio=increase")
    pre.append(f"crop={W * 2}:{H * 2}")
    pre.append("setsar=1")
    chain = [f"[0:v]{','.join(pre)},{camera(path, frames)}[cam]"]
    last = "cam"

    if dust:
        # Two noise layers at different speeds. Scrolling a tiled noise
        # frame is cheap and, screened back at low opacity, reads as lit
        # dust rather than as video noise.
        #
        # The blur is heavy on purpose. Fine noise is detail the encoder
        # cannot predict, and a lightly blurred version of this cost 45
        # Mbps on its own - the clip came out at 65 Mbps against the 7
        # this channel ships at. Blurred into soft motes it drops to a
        # few Mbps, and it reads better: real dust catching light is not
        # sharp.
        for i, (speed, alpha, blur) in enumerate(
                [(26, 0.13, 10), (11, 0.08, 18)]):
            # The noise canvas is twice the frame so the scrolling crop
            # always lands inside it. Cropping a frame-sized canvas with
            # a wrapping offset leaves a hard seam across the picture.
            chain.append(
                f"color=c=black:s={W * 2}x{H * 2}:r={FPS}:d={seconds},"
                f"noise=alls=38:allf=t,boxblur={blur}:1,"
                f"crop={W}:{H}:'mod(t*{speed},{W})':'mod(t*{speed * 0.4},{H})',"
                f"format=gray,colorchannelmixer=aa={alpha}[dust{i}]"
            )
            chain.append(f"[{last}][dust{i}]blend=all_mode=screen:"
                         f"all_opacity=1[dusted{i}]")
            last = f"dusted{i}"

    if flicker:
        # Two out-of-step sine waves, so the brightness never settles
        # into an obvious pulse the way a single wave does. This runs on
        # eq rather than geq: geq evaluates per pixel and costs minutes
        # on a 1080x1920 frame, where eq is a per-frame level shift.
        wob = ("-0.012+0.030*sin(2*PI*t*1.7)"
               "+0.014*sin(2*PI*t*4.3)")
        chain.append(f"[{last}]eq=brightness='{wob}':eval=frame[flick]")
        last = "flick"

    if grain:
        # Light. Heavier grain cost 11 Mbps and muddied the artwork; this
        # is enough to keep a held frame from looking like a photograph.
        chain.append(f"[{last}]noise=alls=2.5:allf=t+u[grain]")
        last = "grain"

    chain.append(f"[{last}]format=yuv420p[out]")

    cmd = ["ffmpeg", "-y", "-v", "error",
           "-loop", "1", "-t", f"{seconds}", "-i", str(still),
           "-filter_complex", ";".join(chain),
           "-map", "[out]", "-c:v", "libx264", "-preset", "medium",
           "-crf", "17", "-pix_fmt", "yuv420p", "-r", str(FPS),
           "-t", f"{seconds}", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:" + chr(10) + r.stderr[-2500:])
    return out


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) < 3:
        raise SystemExit(__doc__)
    path = next((a.split("=", 1)[1] for a in sys.argv
                 if a.startswith("--path=")), "push")
    if path not in PATHS:
        raise SystemExit(f"--path must be one of: {', '.join(PATHS)}")
    crop = next((float(a.split("=", 1)[1]) for a in sys.argv
                 if a.startswith("--crop=")), 9.0)
    out = build(Path(args[0]), float(args[1]), Path(args[2]), path,
                flicker="--flicker" in sys.argv,
                dust="--no-dust" not in sys.argv,
                grain="--no-grain" not in sys.argv,
                crop_bottom=crop)
    print(out)


if __name__ == "__main__":
    main()
