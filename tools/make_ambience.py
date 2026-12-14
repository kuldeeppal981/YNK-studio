"""Builds a story's background ambience from nothing but ffmpeg.

Nothing here is a downloaded track, so there is no licence to clear and
nothing that can be claimed against the channel later. It is synthesised:
filtered noise for wind, a pair of detuned low sines for the drone, and a
slow rumble underneath.

The bed is one continuous sound across the whole video. Music that
changes with every beat would change every seven seconds, which reads as
a fault rather than as scoring - so instead the story is split into a few
sections and each one only shifts the intensity of the same bed.

    python tools/make_ambience.py kuldhara
    python tools/make_ambience.py kuldhara --preset=horror
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent

# Each preset is a recipe for one continuous bed.
#   drone  : (low hz, detune hz, level)
#   wind   : (highpass, lowpass, level)
#   rumble : (hz, level)
PRESETS = {
    "horror": {
        # Two sines a few hz apart beat against each other, which is what
        # makes a drone feel uneasy rather than merely low.
        "drone": (58, 62.5, 0.16),
        "wind": (380, 2100, 0.085),
        "rumble": (31, 0.09),
    },
    "mystery": {
        "drone": (72, 75, 0.12),
        "wind": (500, 2600, 0.07),
        "rumble": (38, 0.06),
    },
    # A tanpura is a drone, which is the one instrument that synthesises
    # honestly: tonic, fifth and octave sounding together, slightly
    # detuned so they beat against one another the way real strings do.
    "epic": {
        "drone": (131, 196.5, 0.17),
        "wind": (240, 1500, 0.045),
        "rumble": (65.5, 0.075),
    },

    "calm": {
        "drone": (96, 97.5, 0.08),
        "wind": (700, 3200, 0.05),
        "rumble": (45, 0.03),
    },
}

SR = 44100

# Where the finished bed should sit. The pipeline then attenuates it by
# config.music.volume, and the narration measures about -19 dB, so this
# lands the ambience roughly 20 dB under the voice: present in the room,
# never competing with a word.
TARGET_DB = -20.0


def mean_db(p: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p),
                        "-af", "volumedetect", "-f", "null", "-"],
                       capture_output=True, text=True)
    for line in r.stderr.splitlines():
        if "mean_volume:" in line:
            return float(line.split("mean_volume:")[1].split("dB")[0])
    raise RuntimeError("level naap nahi paye")


def normalise(path: Path, target: float) -> float:
    """Synthesised beds land wherever their recipe puts them, so the level
    is measured and corrected rather than guessed at in the recipe."""
    gain = target - mean_db(path)
    tmp = path.with_name(path.stem + "_lvl.mp3")
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(path),
                        "-af", f"volume={gain:.2f}dB,alimiter=limit=0.95",
                        "-c:a", "libmp3lame", "-b:a", "192k", str(tmp)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("normalise fail:" + chr(10) + r.stderr[-1500:])
    tmp.replace(path)
    return gain


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def build(seconds: float, preset: str, out: Path) -> Path:
    cfg = PRESETS[preset]
    d_lo, d_hi, d_lvl = cfg["drone"]
    w_hp, w_lp, w_lvl = cfg["wind"]
    r_hz, r_lvl = cfg["rumble"]

    # A little past the end, then trimmed - a fade applied to a source
    # that ends exactly on time can clip its own tail.
    gen = seconds + 2

    inputs = [
        "-f", "lavfi", "-t", f"{gen}", "-i", f"sine=frequency={d_lo}:sample_rate={SR}",
        "-f", "lavfi", "-t", f"{gen}", "-i", f"sine=frequency={d_hi}:sample_rate={SR}",
        "-f", "lavfi", "-t", f"{gen}", "-i", f"sine=frequency={r_hz}:sample_rate={SR}",
        "-f", "lavfi", "-t", f"{gen}", "-i", f"anoisesrc=sample_rate={SR}:color=brown",
    ]

    # Wind is noise that breathes. tremolo refuses anything under 0.1 Hz,
    # and the breathing wanted here is far slower than that, so the gain
    # is driven directly by two sine terms at odd periods - odd so they
    # never line up into an audible loop.
    w_env = "0.55+0.30*sin(2*PI*t/13)+0.15*sin(2*PI*t/31)"
    wind = (f"[3:a]highpass=f={w_hp},lowpass=f={w_lp},"
            f"volume='{w_lvl}*({w_env})':eval=frame[wind]")

    r_env = "0.70+0.30*sin(2*PI*t/47)"
    drone = (f"[0:a]volume={d_lvl}[d1];"
             f"[1:a]volume={d_lvl * 0.8}[d2];"
             f"[2:a]lowpass=f=70,"
             f"volume='{r_lvl}*({r_env})':eval=frame[rum]")

    # The bed rises slowly across the story and eases off at the end, so
    # the last line of narration lands in a quieter room than the middle.
    swell = (f"volume='0.72+0.28*sin(PI*t/{seconds})':eval=frame")

    mix = (f"[d1][d2][rum][wind]amix=inputs=4:duration=longest:normalize=0,"
           f"{swell},"
           f"highpass=f=24,"                     # keep the sub out of the mix
           f"alimiter=limit=0.9,"
           f"afade=t=in:st=0:d=2.5,"
           f"afade=t=out:st={max(seconds - 3.0, 0.1)}:d=3.0,"
           f"atrim=0:{seconds},"
           f"asetpts=N/SR/TB[out]")

    cmd = ["ffmpeg", "-y", "-v", "error", *inputs,
           "-filter_complex", f"{wind};{drone};{mix}",
           "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k",
           "-ar", str(SR), "-ac", "1", str(out)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:" + chr(10) + r.stderr[-2500:])
    return out


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    video_id = args[0]
    preset = next((a.split("=", 1)[1] for a in sys.argv
                   if a.startswith("--preset=")), "")

    if not preset:
        niche = json.loads((ROOT / "queue" / f"{video_id}.json")
                           .read_text(encoding="utf-8")).get("niche", "")
        preset = {"mystery": "horror", "horror": "horror",
                  "facts": "calm"}.get(niche, "mystery")
    if preset not in PRESETS:
        raise SystemExit(f"--preset must be one of: {', '.join(PRESETS)}")

    voice = ROOT / "voiceover" / f"{video_id}.mp3"
    if not voice.exists():
        raise SystemExit(f"{voice} nahi mila - pehle awaaz banayein")
    seconds = duration(voice)

    out = ROOT / "assets" / "music" / f"{video_id}.mp3"
    out.parent.mkdir(parents=True, exist_ok=True)
    # A real piece of music, if one was chosen for this video. It is
    # looped or trimmed to the narration and then levelled like any
    # other bed, so nothing downstream needs to know the difference.
    lib = ROOT / "assets" / "library" / "music"
    chosen = next((lib / f"{video_id}{e}" for e in
                   (".mp3", ".wav", ".m4a", ".ogg", ".flac")
                   if (lib / f"{video_id}{e}").exists()), None)
    if chosen:
        print(f"library se music mila: {chosen.name}")
        subprocess.run(["ffmpeg", "-y", "-v", "error",
                        "-stream_loop", "-1", "-i", str(chosen),
                        "-t", f"{seconds}",
                        "-af", f"afade=t=in:st=0:d=2.5,"
                               f"afade=t=out:st={max(seconds-3,0.1):.2f}:d=3",
                        "-c:a", "libmp3lame", "-b:a", "192k",
                        "-ar", str(SR), "-ac", "1", str(out)],
                       check=True)
    else:
        build(seconds, preset, out)
    gain = normalise(out, TARGET_DB)
    print(f"{preset} ambience -> {out}  ({duration(out):.1f}s)")
    print(f"level {gain:+.1f} dB adjust karke {mean_db(out):.1f} dB par set kiya")


if __name__ == "__main__":
    main()
