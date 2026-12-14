"""Joins voiceover parts into the single file the pipeline expects.

A long script sometimes has to be generated in chunks - a character
limit on the TTS side, or a clipboard that won't carry the whole thing.
This stitches the pieces back together in order, losslessly where the
parts share a codec.

Usage:
    python tools/join_voice.py <video_id> <part1.mp3> <part2.mp3> [...]
    python tools/join_voice.py alien_street_food            # auto-find parts

Auto mode picks up voiceover/<something>_PART1.mp3, _PART2.mp3 ... in
numerical order.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
VOICE_DIR = ROOT / "voiceover"

GAP_SECONDS = 0.35   # a breath between chunks, so the join isn't abrupt


def _run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:\n" + " ".join(cmd) + "\n\n" + r.stderr[-2000:])


def find_parts() -> list[Path]:
    parts = [p for p in VOICE_DIR.glob("*_PART*.mp3")]
    def order(p: Path) -> int:
        m = re.search(r"_PART(\d+)", p.stem)
        return int(m.group(1)) if m else 0
    return sorted(parts, key=order)


def duration(p: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", str(p)],
        capture_output=True, text=True,
    ).stdout.strip()
    return float(out) if out else 0.0


def join(video_id: str, parts: list[Path]) -> Path:
    dest = VOICE_DIR / f"{video_id}.mp3"

    # concat filter rather than the demuxer: the parts may have been
    # exported with different settings, and re-encoding once is safer
    # than gluing mismatched streams together.
    inputs: list[str] = []
    chain: list[str] = []
    idx = 0                       # counts ffmpeg inputs, not list entries -
                                  # a lavfi source adds four argv items, not two
    for i, p in enumerate(parts):
        inputs += ["-i", str(p)]
        chain.append(f"[{idx}:a]")
        idx += 1
        if i < len(parts) - 1:
            inputs += ["-f", "lavfi", "-t", str(GAP_SECONDS), "-i", "anullsrc=r=44100:cl=mono"]
            chain.append(f"[{idx}:a]")
            idx += 1

    n = len(chain)
    filter_complex = "".join(chain) + f"concat=n={n}:v=0:a=1[out]"

    _run([
        "ffmpeg", "-y", *inputs,
        "-filter_complex", filter_complex, "-map", "[out]",
        "-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "1",
        str(dest),
    ])
    return dest


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)

    video_id = args[0]
    parts = [Path(a) for a in args[1:]] or find_parts()
    parts = [p if p.exists() else VOICE_DIR / p.name for p in parts]

    missing = [p for p in parts if not p.exists()]
    if missing:
        raise SystemExit("ye files nahi mili:\n  " + "\n  ".join(str(m) for m in missing))
    if not parts:
        raise SystemExit(f"voiceover/ me koi *_PART*.mp3 nahi mili")

    print("jod rahe hain:")
    for p in parts:
        print(f"  {p.name:34} {duration(p):6.1f}s")

    dest = join(video_id, parts)
    print(f"\nban gaya -> {dest}  ({duration(dest):.1f}s)")
    print("ab pipeline ise apne aap use karegi.")


if __name__ == "__main__":
    main()
