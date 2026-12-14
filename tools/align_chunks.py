"""Aligns a chunked narration one chunk at a time, then merges the result.

Whisper run against a whole two-minute narration can lose a stretch of it
and report nothing for fourteen seconds. The words either side then get
smeared across the hole, which is how a scene ends up frozen on screen
while the voice carries on.

make_narration.py already produced the story in chunks of five beats, and
each chunk is short enough that the model does not drift inside it. So
each one is aligned separately and the timings are mapped back onto the
finished mp3: shifted by where the chunk sits, then divided by the tempo
the join applied. A mistake can then only ever cost one chunk.

    python tools/align_chunks.py kuldhara
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

sys.path.insert(0, str(ROOT / "tools"))

from align import align                                      # noqa: E402
from make_narration import BEATS_PER_CHUNK, GAP_SECONDS      # noqa: E402


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def speech_span(path: Path) -> tuple[float, float]:
    """Where the talking starts and stops inside a chunk. Gemini leaves a
    second or two of room at either end, and spreading words across that
    would start the captions before the voice does."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path),
                        "-af", "silencedetect=noise=-40dB:d=0.35",
                        "-f", "null", "-"], capture_output=True, text=True)
    total = duration(path)
    starts, ends = [], []
    for line in r.stderr.splitlines():
        if "silence_start:" in line:
            starts.append(float(line.split("silence_start:")[1].strip()))
        elif "silence_end:" in line:
            ends.append(float(line.split("silence_end:")[1].split("|")[0]))

    # leading silence runs from 0, so the first silence_end is speech onset
    begin = ends[0] if ends and starts and starts[0] < 0.25 else 0.0
    # trailing silence is one that never ends
    finish = starts[-1] if len(starts) > len(ends) else total
    if finish - begin < 1.0:
        return 0.0, total
    return begin, finish


def spread(texts: list[str], begin: float, finish: float) -> list[dict]:
    """Words laid across a span, each given time in proportion to its
    length. The +1 keeps one-letter words from collapsing to nothing."""
    weights = [len(t) + 1 for t in texts]
    total = sum(weights) or 1
    span = max(finish - begin, 0.1)
    out, used = [], 0
    for text, weight in zip(texts, weights):
        start = begin + span * used / total
        used += weight
        end = begin + span * used / total
        out.append({"text": text, "start": start,
                    "end": max(end, start + 0.08)})
    return out


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)
    video_id = args[0]
    tone = next((a.split("=", 1)[1] for a in sys.argv
                 if a.startswith("--tone=")), "default")

    work = ROOT / "cache" / video_id
    chunk_dir = work / f"narration_{tone}"
    chunks = sorted(chunk_dir.glob("chunk_*.wav"))
    if not chunks:
        raise SystemExit(f"{chunk_dir} me chunks nahi mile")

    final = ROOT / "voiceover" / f"{video_id}.mp3"
    final_len = duration(final)

    raw_lens = [duration(c) for c in chunks]
    raw_total = sum(raw_lens) + GAP_SECONDS * (len(chunks) - 1)
    # The join sped the whole thing up by a fixed factor, so undoing it is
    # one division rather than a per-chunk guess.
    tempo = raw_total / final_len

    print(f"{len(chunks)} chunks, raw {raw_total:.1f}s -> final {final_len:.1f}s "
          f"(tempo {tempo:.4f})")
    print("")

    script = json.loads((ROOT / "queue" / f"{video_id}.json")
                        .read_text(encoding="utf-8"))
    beats = script["beats"]
    # Taken from make_narration rather than divided out of the chunk
    # count. A last short chunk makes those two disagree - twelve beats
    # in chunks of five is 5+5+2, which reads as 4+4+4 - and the final
    # chunk then gets captioned with lines that were never in it.
    per_chunk = BEATS_PER_CHUNK

    words: list[dict] = []
    raw_offset = 0.0
    for i, chunk in enumerate(chunks):
        mine = beats[i * per_chunk:(i + 1) * per_chunk]
        expected = [w for b in mine for w in b["text"].split()]
        heard = align(chunk, cache_path=chunk.with_suffix(".align.json"))

        coverage = len(heard) / max(len(expected), 1)
        if coverage >= 0.92:
            got = [{"text": w["text"],
                    "start": float(w["start"]),
                    "end": float(w["end"])} for w in heard]
            how = f"whisper {100 * coverage:.0f}%"
        else:
            # Whisper dropped too much of this chunk to be trusted with
            # it. What is certain is which lines are in here and where the
            # chunk sits, so the words are spread across its speech by
            # length - longer words taking longer to say. It can drift by
            # a fraction of a second; it cannot leave a hole.
            got = spread(expected, *speech_span(chunk))
            how = f"spread  (whisper {100 * coverage:.0f}%)"

        for w in got:
            words.append({
                "text": w["text"],
                "start": (w["start"] + raw_offset) / tempo,
                "end": (w["end"] + raw_offset) / tempo,
            })
        print(f"  chunk {i + 1}/{len(chunks)}  {len(got):3} words  "
              f"{raw_offset / tempo:6.1f}s - "
              f"{(raw_offset + raw_lens[i]) / tempo:6.1f}s  {how}", flush=True)
        raw_offset += raw_lens[i] + GAP_SECONDS

    words.sort(key=lambda w: w["start"])

    # The same check the pipeline makes, run here so a bad merge is caught
    # before it reaches a render.
    gaps = []
    for a, b in zip(words, words[1:]):
        hole = b["start"] - a["end"]
        if hole > 2.5:
            gaps.append((a["end"], hole))

    out = work / "alignment.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")

    total_expected = sum(len(b["text"].split()) for b in beats)
    print("")
    print(f"{len(words)} words (script me {total_expected}) "
          f"= {100 * len(words) / total_expected:.0f}% coverage")
    if gaps:
        for at, hole in gaps:
            print(f"CHETAVNI: {hole:.1f}s ka gap {at:.1f}s par")
    else:
        print("koi bada gap nahi - captions atkenge nahi")
    print(f"-> {out}")


if __name__ == "__main__":
    main()
