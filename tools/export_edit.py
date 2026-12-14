"""Packs a script's finished pieces for editing somewhere else.

The pipeline renders a whole video by itself, but an editor with a real
sound library can do things this project cannot - a piano is a recording,
not a sum of sine waves. So the split is: the pipeline makes what it is
good at (free artwork, narration, and caption timings taken from the
script rather than guessed by ear), and the editor adds what it is good
at (music, effects, and a mix judged by someone who can hear it).

The timings are the valuable part. Any editor can auto-caption Hindi
audio, but it is listening and guessing; this alignment knows the script,
so it places the words instead of recognising them.

Two subtitle files come out, because they answer different needs:
one cue per beat for plain captions, and one cue per word for the
karaoke-style highlight that Shorts use.

    python tools/export_edit.py wo-message-jo-send-nahi-hua
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from schema import Script   # noqa: E402


def stamp(seconds: float) -> str:
    """SRT wants hours:minutes:seconds,milliseconds."""
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt(cues: list[tuple[float, float, str]]) -> str:
    out = []
    for i, (start, end, text) in enumerate(cues, 1):
        # A zero-length cue is dropped silently by some editors, so every
        # cue is given at least a frame of life.
        end = max(end, start + 0.04)
        out.append(f"{i}{chr(10)}{stamp(start)} --> {stamp(end)}"
                   f"{chr(10)}{text}{chr(10)}")
    return chr(10).join(out)


def by_beat(words: list[dict], beats: list) -> list[tuple[float, float, str]]:
    """One cue per beat, cut by each beat's own word count.

    The alignment is a flat list in script order, so walking it with the
    beats' word counts lands every beat on its own span without having
    to match the text - which matters, because a chunk Whisper heard
    poorly was filled in by spreading and would never match.
    """
    cues, at = [], 0
    for beat in beats:
        count = len(beat.text.split())
        span = words[at:at + count]
        at += count
        if not span:
            continue
        cues.append((span[0]["start"], span[-1]["end"], beat.text))
    return cues


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    video_id = sys.argv[1]

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    cache = ROOT / "cache" / video_id
    align_file = cache / "alignment.json"
    if not align_file.exists():
        raise SystemExit(f"alignment.json nahi mila - pehle chalayein:"
                         f"{chr(10)}  python tools/align_chunks.py {video_id}")
    words = json.loads(align_file.read_text(encoding="utf-8"))

    out = ROOT / "output" / video_id / "for_editor"
    out.mkdir(parents=True, exist_ok=True)

    beat_cues = by_beat(words, script.beats)
    (out / "captions_beats.srt").write_text(srt(beat_cues), encoding="utf-8")
    (out / "captions_words.srt").write_text(
        srt([(w["start"], w["end"], w["text"]) for w in words]),
        encoding="utf-8")

    # voiceover/ holds the finished read - the one whose speed was set
    # after measuring it. The chunk cache still has the raw join, and
    # shipping that would hand the editor audio the captions no longer
    # match.
    narration = ROOT / "voiceover" / f"{video_id}.mp3"
    if not narration.exists():
        narration = cache / "narration_default" / "joined.mp3"
    if narration.exists():
        shutil.copy2(narration, out / "narration.mp3")

    # The editor needs to know which picture belongs to which moment, and
    # the scene line explains what it was meant to show.
    sheet = [f"{script.title}  |  {script.aspect}  |  "
             f"{len(script.beats)} beats", ""]
    for i, (beat, cue) in enumerate(zip(script.beats, beat_cues), 1):
        sheet.append(f"{i:2d}  {stamp(cue[0])} - {stamp(cue[1])}")
        sheet.append(f"    {beat.text}")
        sheet.append(f"    [{beat.camera or 'auto'}] {beat.scene}")
        if beat.palette:
            sheet.append(f"    rang: {beat.palette}")
        sheet.append("")
    (out / "shotlist.txt").write_text(chr(10).join(sheet), encoding="utf-8")

    # Whatever artwork exists gets copied under a name that sorts in
    # story order, so dragging the folder into a timeline keeps it.
    scenes = cache / "scenes"
    shots = out / "shots"
    copied = 0
    if scenes.exists():
        shots.mkdir(exist_ok=True)
        for i in range(len(script.beats)):
            for suffix in (".mp4", ".mov", ".png"):
                src = scenes / f"beat_{i:03d}{suffix}"
                if src.exists():
                    shutil.copy2(src, shots / f"{i + 1:02d}{suffix}")
                    copied += 1
                    break

    print(f"{script.title}")
    print(f"  captions_beats.srt   {len(beat_cues)} cues")
    print(f"  captions_words.srt   {len(words)} cues")
    print(f"  narration.mp3        {'ok' if narration.exists() else 'nahi mila'}")
    print(f"  shotlist.txt         {len(script.beats)} beats")
    print(f"  shots/               {copied} files")
    print("")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
