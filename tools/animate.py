"""Turns a script's stills into moving shots, one per beat.

The camera path is chosen from what the scene says it is doing, so a
shot written as "pull back" pulls back and a shot written as "pushing
through" pushes in. Neighbouring beats that would otherwise land on the
same path are nudged apart, because two identical moves in a row is what
makes a stills video feel like a slideshow.

    python tools/animate.py kuldhara
    python tools/animate.py kuldhara --only=3,4
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

from motion import build, PATHS          # noqa: E402
from schema import Script                # noqa: E402

# What each shape means in pixels. A Short is vertical; a YouTube
# video is the usual horizontal frame.
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080)}

WORDS_PER_SEC = 391 / 147.0

# Rendered a little longer than the narration needs. The pipeline trims
# each clip to its measured span; a clip that falls short instead freezes
# on its last frame, which is the one failure worth paying frames to avoid.
HEADROOM = 1.8

# Read in order - the first phrase the scene contains wins.
CUES = [
    (("pull back", "pulling back", "rising slowly", "rises"), "pull"),
    (("push", "pushing", "drift forward", "closes in", "moving towards",
      "towards"), "drift"),
    (("moving slowly down", "down a", "descending", "sinking"), "down"),
    (("turn", "glances back", "looks back"), "pan_l"),
    (("across", "passing", "walking away", "moving away"), "pan_r"),
    (("settling on", "opened", "placed down", "seated"), "push"),
]

# A scene lit by a live flame gets the flicker; one lit by the moon does
# not, or the whole film starts to throb.
FLAME = ("lantern", "lamp", "fire", "flame", "lamplight", "torch", "lit by")

# Drifting dust and film grain belong to a dark, photographed-looking
# story. On a flat cartoon explainer they read as a dirty screen, so they
# are switched on by what the script says its artwork is.
ATMOSPHERIC = ("cinematic", "moonlit", "night", "noir", "dark", "film grain",
               "dust", "painterly", "realistic", "shadows")


def is_atmospheric(style: str) -> bool:
    low = style.lower()
    if "cartoon" in low or "sticker" in low or "doodle" in low:
        return False
    return any(w in low for w in ATMOSPHERIC)


# What an unmatched beat falls back to, in order. A scene written as a
# cartoon pose says nothing about the camera, so most beats of an
# explainer match no cue - and defaulting them all to one move made
# fifteen shots that pushed in and out, in and out, for the whole video.
FALLBACK = ("push", "pan_l", "pull", "drift", "pan_r", "down", "up")


def pick_path(scene: str, nth: int = 0) -> str:
    """The move the scene asks for, or the next one in the rotation."""
    low = scene.lower()
    for phrases, path in CUES:
        if any(p in low for p in phrases):
            return path
    return FALLBACK[nth % len(FALLBACK)]


def has_flame(scene: str) -> bool:
    return any(w in scene.lower() for w in FLAME)



def beat_spans(video_id: str, script) -> list[float]:
    """Each beat's spoken length, taken from the aligned narration.

    The alignment is a flat list of words in script order, so walking it
    with each beat's word count lands every beat on its own stretch of
    the timeline without having to match the text - which matters,
    because a passage Whisper heard poorly was filled in by spreading and
    would never match.
    """
    path = ROOT / "cache" / video_id / "alignment.json"
    if not path.exists():
        return []
    words = json.loads(path.read_text(encoding="utf-8"))
    starts, at = [], 0
    for beat in script.beats:
        count = len(beat.text.split())
        piece = words[at:at + count]
        at += count
        if not piece:
            return []
        starts.append((piece[0]["start"], piece[-1]["end"]))

    # A beat holds the screen until the next one speaks, not until its
    # own last word ends. The pauses between beats belong to the shot
    # that is still on screen - measured the other way, the picture runs
    # out several seconds before the narration does.
    spans = []
    for i, (start, end) in enumerate(starts):
        nxt = starts[i + 1][0] if i + 1 < len(starts) else end
        spans.append(round(max(nxt, end) - start, 2))
    return spans


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    video_id = args[0]
    only = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--only=")), "")
    wanted = {int(x) for x in only.split(",") if x.strip()} if only else None

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    stills = ROOT / "cache" / video_id / "stills"
    scenes = ROOT / "cache" / video_id / "scenes"
    scenes.mkdir(parents=True, exist_ok=True)

    # Resolve the paths first so a repeat can see its neighbour.
    # A beat may name its own camera move. Guessing from the scene text
    # is a fallback, not a preference - the writer knows whether a shot
    # should close in on someone or pull away from them, and the words
    # "he sits down" carry no hint either way.
    chosen = []
    for i, b in enumerate(script.beats):
        asked = (getattr(b, "camera", "") or "").strip()
        if asked and asked in PATHS:
            chosen.append(asked)
        elif asked:
            print(f"  beat {i+1}: '{asked}' naam ka camera path nahi hai "
                  f"({', '.join(PATHS)}) - khud chun rahe hain")
            chosen.append(pick_path(b.scene, i))
        else:
            chosen.append(pick_path(b.scene, i))
    alt = {"push": "drift", "drift": "push", "pan_l": "pan_r",
           "pan_r": "pan_l", "pull": "up", "down": "push", "up": "pull"}
    asked_for = {i for i, b in enumerate(script.beats)
                 if (getattr(b, "camera", "") or "").strip() in PATHS}
    for i in range(1, len(chosen)):
        if chosen[i] == chosen[i - 1] and i not in asked_for:
            chosen[i] = alt.get(chosen[i], "push")

    size = SIZES.get(getattr(script, "aspect", "9:16"), SIZES["9:16"])
    atmos = is_atmospheric(script.style or "")
    print(f"  frame: {size[0]}x{size[1]}  ({getattr(script, 'aspect', '9:16')})")
    print(f"  style: {'atmospheric (dhool + grain)' if atmos else 'flat (saaf, bina dhool)'}")
    print("")

    # Once the narration has been aligned, every beat's real length is
    # known, and guessing it from a words-per-second average is strictly
    # worse - the model does not read at the average. Without an
    # alignment the estimate is still the only thing available.
    spans = beat_spans(video_id, script)
    if spans:
        print(f"  lambai: alignment se ({sum(spans):.1f}s kul)")
    else:
        print(f"  lambai: andaaze se ({WORDS_PER_SEC} words/sec) - "
              f"alignment nahi mila")
    print("")

    made = 0
    for i, beat in enumerate(script.beats):
        n = i + 1
        if wanted and n not in wanted:
            continue
        still = stills / f"beat_{i:03d}.png"
        if not still.exists():
            print(f"  beat {n:2}  still nahi hai - chhoda")
            continue

        secs = spans[i] if spans else (
            len(beat.text.split()) / WORDS_PER_SEC + HEADROOM)
        path = chosen[i]
        flick = atmos and has_flame(beat.scene)
        out = scenes / f"beat_{i:03d}.mp4"
        build(still, round(secs, 2), out, path, flicker=flick,
              dust=atmos, grain=atmos, size=size)
        made += 1
        print(f"  beat {n:2}  {path:6}{'  +flicker' if flick else '':10}"
              f"  {secs:4.1f}s  -> {out.name}", flush=True)

    print("")
    print(f"{made} clips ban gaye -> {scenes}")


if __name__ == "__main__":
    main()
