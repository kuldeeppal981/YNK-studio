"""Lays sound effects onto a story's ambience bed at the right beats.

The effects are synthesised, not sampled, so there is no licence to clear
on a monetised channel.

They are mixed into the ambience track rather than added as a new input
to the render, which keeps the pipeline untouched. That also fixes the
levels for free: the finished bed is attenuated by config.music.volume on
the way into the video, so an effect written loud here lands at about the
right distance under the narration there.

The script says where they go, as an "sfx" list:

    "sfx": [{"beat": 13, "effect": "boom"},
            {"beat": 21, "effect": "riser"}]

A "beat" is the beat number as the script counts them, and the effect
lands on that beat's first word.

    python tools/make_sfx.py roopkund
    python tools/make_sfx.py roopkund --list
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

SR = 44100

# Each recipe is an ffmpeg source expression and how long it runs.
# aevalsrc lets the waveform be written as maths, which is the whole
# reason these can exist without a sample library.
EFFECTS: dict[str, tuple[str, float]] = {
    # A struck low note that decays fast - the full stop under a reveal.
    "boom": ("0.85*sin(2*PI*52*t)*exp(-3.2*t)"
             "+0.25*sin(2*PI*104*t)*exp(-5.0*t)", 2.2),

    # Rising pitch and rising volume together, so it feels like something
    # is coming. Meant to end exactly where the next line begins.
    "riser": ("0.45*sin(2*PI*(110+620*t/2.6)*t)*(t/2.6)*(t/2.6)", 2.6),

    # A long low swell that sits under a sentence rather than hitting it.
    "drone": ("0.40*sin(2*PI*48*t)*sin(PI*t/4.0)"
              "+0.18*sin(2*PI*72.5*t)*sin(PI*t/4.0)", 4.0),

    # Two thumps, a heartbeat apart.
    "heartbeat": ("0.7*sin(2*PI*46*t)*exp(-9*t)"
                  "+0.5*sin(2*PI*46*(t-0.34))*exp(-9*(t-0.34))*gt(t,0.34)", 1.4),

    # A quick downward sweep for a cut or a turn.
    "whoosh": ("0.5*sin(2*PI*(900-700*t/0.9)*t)*sin(PI*t/0.9)", 0.9),

    # --- things in the world, not moods ---------------------------------
    # These are approximations, not recordings. A real bell has dozens of
    # partials; three inharmonic ones decaying at different rates is
    # enough for a viewer to name the object, which is all a story needs.

    # Bicycle bell: two strikes, metal partials deliberately not in tune
    # with each other - that mistuning is what makes metal sound metal.
    "bell": ("(0.55*sin(2*PI*2170*t)+0.30*sin(2*PI*3260*t)"
             "+0.15*sin(2*PI*5310*t))*exp(-7*t)"
             "+(0.55*sin(2*PI*2170*(t-0.26))+0.30*sin(2*PI*3260*(t-0.26))"
             "+0.15*sin(2*PI*5310*(t-0.26)))*exp(-7*(t-0.26))*gt(t,0.26)",
             1.6),

    # A door shutting: the heavy body of it, then the latch.
    "door": ("0.80*sin(2*PI*68*t)*exp(-13*t)"
             "+0.22*sin(2*PI*1750*(t-0.06))*exp(-50*(t-0.06))*gt(t,0.06)",
             1.2),

    # Four unhurried footsteps.
    "steps": ("0.45*sin(2*PI*96*mod(t,0.52))*exp(-26*mod(t,0.52))", 2.1),

    # --- horror -----------------------------------------------------
    # A sub-bass falling away under the floor. Felt more than heard,
    # which is why it works where a loud hit does not.
    "subdrop": ("0.95*sin(2*PI*(95-70*t/2.8)*t)*(1-t/2.8)", 2.8),

    # The sting. Harsh, short, and deliberately slightly out of tune
    # with itself - two close frequencies beating against each other is
    # what makes a sound feel wrong rather than merely loud.
    "sting": ("(0.55*sin(2*PI*440*t)+0.50*sin(2*PI*466*t)"
              "+0.30*sin(2*PI*880*t))*exp(-9*t)"
              "+0.60*sin(2*PI*58*t)*exp(-4*t)", 2.0),

    # Glass holding a note long after it was struck.
    "glass": ("(0.40*sin(2*PI*1270*t)+0.28*sin(2*PI*1933*t)"
              "+0.18*sin(2*PI*2847*t)+0.12*sin(2*PI*4120*t))*exp(-1.3*t)",
              4.5),

    # A slow heart, heavier and further apart than the ordinary one.
    "heartslow": ("0.80*sin(2*PI*41*t)*exp(-7*t)"
                  "+0.60*sin(2*PI*41*(t-0.42))*exp(-7*(t-0.42))*gt(t,0.42)"
                  "+0.80*sin(2*PI*41*(t-1.30))*exp(-7*(t-1.30))*gt(t,1.30)"
                  "+0.60*sin(2*PI*41*(t-1.72))*exp(-7*(t-1.72))*gt(t,1.72)",
                  2.6),

    # --- the epic, Indian ------------------------------------------
    # A conch. Breathy and ragged rather than clean, so its partials sit
    # slightly out of tune with each other and the note swells in
    # instead of starting at full.
    "shankh": ("(0.50*sin(2*PI*262*t)+0.34*sin(2*PI*393*t)"
               "+0.20*sin(2*PI*524*t)+0.12*sin(2*PI*661*t))"
               "*(1-exp(-6*t))*exp(-0.55*t)"
               "*(1+0.05*sin(2*PI*5.5*t))", 4.5),

    # A war drum struck once: a low body that bends downward as it
    # decays, which is what a stretched skin does.
    "dhol": ("0.90*sin(2*PI*(92-30*t)*t)*exp(-7*t)"
             "+0.35*sin(2*PI*160*t)*exp(-16*t)", 1.6),

    # The same drum rolling and gathering pace - an army arriving.
    "nagada": ("0.70*sin(2*PI*88*t)*exp(-22*mod(t,0.26))*(0.45+0.55*t/3.4)",
               3.4),

    # A flute's breath: one held note with a slow waver, the way a
    # bansuri note never sits perfectly still.
    "bansuri": ("(0.42*sin(2*PI*392*t*(1+0.004*sin(2*PI*4.6*t)))"
                "+0.14*sin(2*PI*784*t)+0.05*sin(2*PI*1176*t))"
                "*(1-exp(-9*t))*exp(-0.42*t)", 4.0),

    # A phone or a bank alert: two notes, the second higher.
    "notify": ("0.40*sin(2*PI*880*t)*exp(-7*t)"
               "+0.40*sin(2*PI*1320*(t-0.18))*exp(-7*(t-0.18))*gt(t,0.18)",
               1.2),
}

# Effects made of filtered noise instead of a formula - ice, wind, and
# anything else whose character is texture rather than pitch.
NOISE_EFFECTS: dict[str, tuple[str, float]] = {
    "ice": ("anoisesrc=color=white:sample_rate=44100:duration=1.3,"
            "highpass=f=2600,"
            "volume='0.5*exp(-7*t)':eval=frame", 1.3),
    "gust": ("anoisesrc=color=brown:sample_rate=44100:duration=3.2,"
             "highpass=f=320,lowpass=f=2400,"
             "volume='0.55*sin(PI*t/3.2)':eval=frame", 3.2),

    # Typing: short bright clicks on a repeating interval. mod() makes
    # the envelope restart, which is cheaper than writing out each key.
    "keyboard": ("anoisesrc=color=white:sample_rate=44100:duration=2.6,"
                 "highpass=f=1700,lowpass=f=6500,"
                 "volume='0.5*exp(-70*mod(t,0.145))':eval=frame", 2.6),

    # An engine turning over and then settling into an idle.
    "engine": ("anoisesrc=color=brown:sample_rate=44100:duration=3.0,"
               "lowpass=f=420,"
               "volume='0.30*(1-exp(-6*t))*(0.75+0.25*sin(2*PI*7*t))':eval=frame",
               3.0),

    # Breath that is not yours. Band-limited noise pulsing at a slow
    # rhythm; the lowpass is what keeps it a body rather than a hiss.
    "breath": ("anoisesrc=color=pink:sample_rate=44100:duration=4.4,"
               "highpass=f=180,lowpass=f=1100,"
               "volume='0.42*abs(sin(2*PI*t/1.45))*(0.7+0.3*sin(2*PI*t/4.4))'"
               ":eval=frame", 4.4),

    # Whisper: speech-band noise shaped so it rises into nothing, which
    # is how a reversed recording reads to the ear.
    "whisper": ("anoisesrc=color=pink:sample_rate=44100:duration=3.0,"
                "highpass=f=900,lowpass=f=4200,"
                "volume='0.30*(t/3.0)*(t/3.0)*abs(sin(2*PI*t*3.1))':eval=frame",
                3.0),

    # Room tone for a place that should be empty. Almost nothing, and
    # that almost is the point.
    "roomtone": ("anoisesrc=color=brown:sample_rate=44100:duration=5.0,"
                 "lowpass=f=600,"
                 "volume='0.18*(0.7+0.3*sin(2*PI*t/5.0))':eval=frame", 5.0),

    # Wings beating against something. Fast soft bursts, dying away as
    # the bird gives up - the envelope is the whole story here.
    "wings": ("anoisesrc=color=pink:sample_rate=44100:duration=2.4,"
              "highpass=f=400,lowpass=f=3000,"
              "volume='0.55*exp(-25*mod(t,0.11))*exp(-1.1*t)':eval=frame", 2.4),

    # Distant road, swelling and falling - a city outside a window.
    "traffic": ("anoisesrc=color=brown:sample_rate=44100:duration=4.0,"
                "highpass=f=150,lowpass=f=1300,"
                "volume='0.34*(0.6+0.4*sin(2*PI*t/4.0))':eval=frame", 4.0),
}


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def beat_starts(video_id: str, beat_texts: list[str]) -> list[float]:
    """Where each beat begins in the finished audio.

    Uses the same alignment the render uses, so an effect placed on a
    beat lands on the same frame as that beat's picture.
    """
    from types import SimpleNamespace
    from pipeline import _spans_from_words          # noqa: E402
    align = ROOT / "cache" / video_id / "alignment.json"
    raw = json.loads(align.read_text(encoding="utf-8"))
    # alignment.json stores plain dicts; the splitter reads attributes.
    words = [SimpleNamespace(text=w["text"], start=float(w["start"]),
                             end=float(w["end"])) for w in raw]
    return [s for s, _ in _spans_from_words(words, beat_texts)]


LIBRARY = ROOT / "assets" / "library" / "sfx"


def from_library(name: str, dest: Path) -> float | None:
    """A real recording of this effect, if one has been dropped in.

    Synthesis has a ceiling: a drone is honest maths, but a flute or a
    conch is breath, wood and resonance, and a sum of sine waves only
    ever gets the shape. So assets/library/sfx/<name>.<ext> overrides
    the formula, and everything downstream stays the same.
    """
    for ext in (".wav", ".mp3", ".m4a", ".ogg", ".flac"):
        src = LIBRARY / f"{name}{ext}"
        if src.exists():
            r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src),
                                "-ac", "1", "-ar", str(SR), str(dest)],
                               capture_output=True, text=True)
            if r.returncode == 0:
                return duration(dest)
    return None


def synth(name: str, dest: Path) -> float:
    """Renders one effect to its own wav, from the library if it has one."""
    real = from_library(name, dest)
    if real is not None:
        return real
    if name in EFFECTS:
        expr, secs = EFFECTS[name]
        src = f"aevalsrc='{expr}':s={SR}:d={secs}"
    elif name in NOISE_EFFECTS:
        src, secs = NOISE_EFFECTS[name]
    else:
        raise SystemExit(f"'{name}' naam ka effect nahi hai. "
                         f"Available: {', '.join(all_effects())}")

    # A hard start or stop on any of these clicks, so both ends are eased.
    chain = f"{src},afade=t=in:st=0:d=0.02,afade=t=out:st={secs - 0.08:.2f}:d=0.08"
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi",
                        "-i", chain, "-ac", "1", "-ar", str(SR), str(dest)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"'{name}' bana nahi:" + chr(10) + r.stderr[-1500:])
    return secs


def all_effects() -> list[str]:
    return sorted([*EFFECTS, *NOISE_EFFECTS])


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--list" in sys.argv:
        print("effects:", ", ".join(all_effects()))
        if not args:
            return
    if not args:
        raise SystemExit(__doc__)

    video_id = args[0]
    script = json.loads((ROOT / "queue" / f"{video_id}.json")
                        .read_text(encoding="utf-8"))
    cues = script.get("sfx", [])
    if not cues:
        print(f"{video_id} ke script me koi 'sfx' nahi hai - kuch nahi badla.")
        return

    bed = ROOT / "assets" / "music" / f"{video_id}.mp3"
    if not bed.exists():
        raise SystemExit(f"{bed} nahi mila - pehle make_ambience chalayein")

    # Keep the untouched bed, so a re-run layers onto the original rather
    # than onto a copy that already has effects in it.
    clean = ROOT / "cache" / video_id / "ambience_clean.mp3"
    clean.parent.mkdir(parents=True, exist_ok=True)
    if not clean.exists():
        clean.write_bytes(bed.read_bytes())

    starts = beat_starts(video_id, [b["text"] for b in script["beats"]])
    work = ROOT / "cache" / video_id / "sfx"
    work.mkdir(parents=True, exist_ok=True)

    total = duration(clean)
    inputs = ["-i", str(clean)]
    chains = ["[0:a]volume=1.0[bed]"]
    mixes = ["[bed]"]

    print(f"{script['title']}")
    print(f"{len(cues)} effects, bed {total:.1f}s")
    print("")

    for n, cue in enumerate(cues):
        name = cue["effect"]
        beat = int(cue["beat"])
        if not 1 <= beat <= len(starts):
            print(f"  beat {beat} hai hi nahi - chhoda")
            continue
        # An effect can be nudged off its beat; a riser usually wants to
        # land a little early so its peak is on the first word.
        at = max(starts[beat - 1] + float(cue.get("offset", 0.0)), 0.0)
        gain = float(cue.get("gain", 1.0))

        wav = work / f"{n:02d}_{name}.wav"
        secs = synth(name, wav)
        inputs += ["-i", str(wav)]
        idx = n + 1
        chains.append(f"[{idx}:a]volume={gain},"
                      f"adelay={int(at * 1000)}|{int(at * 1000)}[s{n}]")
        mixes.append(f"[s{n}]")
        print(f"  beat {beat:2}  {name:10} {at:6.1f}s  ({secs:.1f}s, gain {gain})")

    filt = ";".join(chains) + ";" + "".join(mixes) + \
        f"amix=inputs={len(mixes)}:duration=first:normalize=0[m];" \
        f"[m]alimiter=limit=0.95,atrim=0:{total}[out]"

    out = work / "bed_with_sfx.mp3"
    r = subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs,
                        "-filter_complex", filt, "-map", "[out]",
                        "-c:a", "libmp3lame", "-b:a", "192k",
                        "-ar", str(SR), "-ac", "1", str(out)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("mix fail:" + chr(10) + r.stderr[-2000:])

    bed.write_bytes(out.read_bytes())
    print("")
    print(f"-> {bed}  ({duration(bed):.1f}s)")
    print("render ab isi track ko uthayegi.")


if __name__ == "__main__":
    main()
