"""Hindi voiceover via Microsoft Edge neural TTS (free, no API key).

Returns the audio file plus per-word timings, which is what makes
karaoke-style captions possible without any paid alignment service.
"""
from __future__ import annotations

import asyncio
import re
from dataclasses import dataclass
from pathlib import Path

import edge_tts

# Edge returns offsets in 100-nanosecond ticks.
TICKS_PER_SECOND = 10_000_000

PUNCT = re.compile(r"[\u0964\u0965.,!?;:\"'\-\u2014\u2013()\[\]]")


@dataclass
class Word:
    text: str
    start: float
    end: float


def normalize(word: str) -> str:
    return PUNCT.sub("", word).strip().lower()


async def _synthesize(text: str, out_path: Path, voice: dict) -> list[Word]:
    comm = edge_tts.Communicate(
        text,
        voice["name"],
        rate=voice.get("rate", "+0%"),
        pitch=voice.get("pitch", "+0Hz"),
        volume=voice.get("volume", "+0%"),
        boundary="WordBoundary",
    )
    words: list[Word] = []
    with out_path.open("wb") as fh:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                fh.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / TICKS_PER_SECOND
                end = start + chunk["duration"] / TICKS_PER_SECOND
                words.append(Word(chunk["text"], start, end))
    if not words:
        raise RuntimeError("Edge TTS ne word timings nahi diye - text khaali to nahi?")
    return words


def speak(text: str, out_path: Path, voice: dict) -> list[Word]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    return asyncio.run(_synthesize(text, out_path, voice))


def split_by_segments(words: list[Word], segments: list[str]) -> list[tuple[float, float]]:
    """Map each script beat onto a (start, end) window in the voiceover.

    The TTS reads the beats back-to-back in order, so consuming one word per
    token is enough - but we verify against the expected token to catch the
    case where Edge merges or splits a word (numbers, abbreviations).
    """
    spans: list[tuple[float, float]] = []
    cursor = 0
    for seg in segments:
        expected = [normalize(w) for w in seg.split() if normalize(w)]
        if not expected:
            spans.append((words[cursor].start if cursor < len(words) else words[-1].end,) * 2)
            continue
        start_idx = min(cursor, len(words) - 1)
        take = len(expected)
        # Edge occasionally emits fewer boundaries than whitespace tokens.
        # Re-sync by looking for the last expected token near the estimate.
        end_idx = min(cursor + take, len(words)) - 1
        tail = normalize(expected[-1])
        for probe in range(max(end_idx - 2, start_idx), min(end_idx + 3, len(words))):
            if normalize(words[probe].text) == tail:
                end_idx = probe
                break
        end_idx = max(end_idx, start_idx)
        spans.append((words[start_idx].start, words[end_idx].end))
        cursor = end_idx + 1
    return spans
