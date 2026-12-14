"""Aligns a script to a narration recorded somewhere else.

align_chunks.py works on narration this project generated, where the
audio arrives already cut into known groups of beats. A voiceover made
in another tool is one unbroken file with no such seams, so the beats
have to be found inside it.

Whisper is asked for the whole file in windows rather than in one go.
Asked for a minute at once it has been seen to stop transcribing part
way through and report what it heard as if that were the end - on this
project's own narration it returned 36 seconds of a 54 second file. A
window that ends is a window that cannot quietly truncate.

The script's words are then laid along the words that were heard. Both
are the same speech in the same order, so walking them together by
position places every beat without having to match Hindi text that the
recogniser spells its own way.

    python tools/align_voice.py magarmach-aur-eel
    python tools/align_voice.py magarmach-aur-eel --window=15
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from align import transcribe_words            # noqa: E402
from schema import Script                     # noqa: E402

WINDOW = 20.0


def duration(path: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", str(path)],
        capture_output=True, text=True).stdout.strip()
    return float(out)


def heard_words(audio: Path, window: float) -> list[dict]:
    """Every word in the file, transcribed a window at a time."""
    total = duration(audio)
    words: list[dict] = []
    start = 0.0
    with tempfile.TemporaryDirectory() as tmp:
        n = 0
        while start < total - 0.2:
            span = min(window, total - start)
            piece = Path(tmp) / f"w{n:03d}.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-v", "error", "-ss", str(start),
                 "-t", str(span), "-i", str(audio),
                 "-ar", "16000", "-ac", "1", str(piece)],
                check=True)
            got = transcribe_words(piece)
            for w in got:
                words.append({"text": w["text"],
                              "start": w["start"] + start,
                              "end": w["end"] + start})
            print(f"  {start:5.1f}s - {start + span:5.1f}s   "
                  f"{len(got):3d} words", flush=True)
            start += span
            n += 1
    return words


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    video_id = args[0]
    window = float(next((a.split("=", 1)[1] for a in sys.argv
                         if a.startswith("--window=")), str(WINDOW)))

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))
    audio = ROOT / "voiceover" / f"{video_id}.mp3"
    if not audio.exists():
        raise SystemExit(f"narration nahi mili: {audio}")

    total = duration(audio)
    script_words = [w for b in script.beats for w in b.text.split()]
    print(f"{script.title}")
    print(f"{len(script.beats)} beats, {len(script_words)} words, "
          f"audio {total:.1f}s")
    print("")

    heard = heard_words(audio, window)
    if not heard:
        raise SystemExit("audio me kuch sunai nahi diya")
    covered = heard[-1]["end"]
    print("")
    print(f"suna gaya: {len(heard)} words, {covered:.1f}s / {total:.1f}s "
          f"({100 * covered / total:.0f}%)")

    # The two readings are the same speech, so a word's place in the
    # script is its place in what was heard. Scaling one onto the other
    # puts every script word on a real timestamp rather than on an
    # assumed speaking rate.
    out = []
    for i, word in enumerate(script_words):
        a = heard[min(int(i * len(heard) / len(script_words)),
                      len(heard) - 1)]
        b = heard[min(int((i + 1) * len(heard) / len(script_words)),
                      len(heard) - 1)]
        out.append({"text": word, "start": a["start"],
                    "end": max(b["start"], a["end"])})
    out[-1]["end"] = total

    dest = ROOT / "cache" / video_id / "alignment.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"-> {dest}")


if __name__ == "__main__":
    main()
