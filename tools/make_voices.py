"""Generates a multi-voice dialogue track for a script.

Each beat is spoken by the character the script assigns to it, in that
character's own voice, and the pieces are joined in order. That is what
makes a two-alien argument sound like two aliens rather than one person
reading both halves.

Voices come from Gemini TTS, which returns raw PCM; each piece is wrapped
as WAV, then the lot is concatenated to voiceover/<video_id>.mp3.

Usage:
    python tools/make_voices.py <video_id>
    python tools/make_voices.py alien_street_food --preview   # 3 beats only
    python tools/make_voices.py kuldhara --edge --tone=horror
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
import wave
from pathlib import Path

import requests

ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "src"))

from schema import Script   # noqa: E402

VOICE_DIR = ROOT / "voiceover"
MODEL = "gemini-2.5-flash-preview-tts"
ENDPOINT = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"

NARRATOR_VOICE = "Charon"     # used when a beat names no speaker
GAP_SECONDS = 0.20            # beat between lines, so replies don't overlap

# Edge TTS is the only engine here with no daily cap. It ships just two
# Hindi voices, so characters are told apart by shifting speed and pitch
# on top of them - a strung-out alien and a laid-back one read very
# differently even from the same larynx.
EDGE_CAST = {
    # Big pitch shifts are what make a synthetic voice sound synthetic,
    # so the characters are separated mostly by pace and only nudged in
    # pitch - enough to tell apart, not enough to sound processed.
    "alien1":    ("hi-IN-MadhurNeural", "+24%", "+22Hz"),
    "alien2":    ("hi-IN-MadhurNeural", "-2%",  "-16Hz"),
    "stallwala": ("hi-IN-MadhurNeural", "+14%", "+8Hz"),
    "local":     ("hi-IN-MadhurNeural", "+18%", "-6Hz"),
    "":          ("hi-IN-MadhurNeural", "+0%",  "+0Hz"),
}

# How the narrator carries a story. A fact explainer wants pace; a horror
# story wants the opposite - slower and lower, so the pauses do the work.
TONES = {
    "default": ("+0%",  "+0Hz"),
    "horror":  ("-9%",  "-14Hz"),
    "calm":    ("-4%",  "-4Hz"),
}


def edge_settings(speaker: str, tone: str) -> tuple[str, str, str]:
    """A character's own delivery, shifted by the story's tone.

    The tone only moves the narrator. A character already has a chosen
    pace that is the one thing telling them apart from the others, and
    bending that on top of the tone would blur it.
    """
    voice, rate, pitch = EDGE_CAST.get(speaker, EDGE_CAST[""])
    if speaker:
        return voice, rate, pitch
    t_rate, t_pitch = TONES.get(tone, TONES["default"])
    return voice, t_rate, t_pitch


def speak_edge(text: str, speaker: str, dest: Path, tone: str = "default") -> None:
    """Same voice, different body language - no quota, no key."""
    import asyncio
    import edge_tts

    voice, rate, pitch = edge_settings(speaker, tone)

    async def run():
        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        with dest.open("wb") as fh:
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    fh.write(chunk["data"])

    asyncio.run(run())


def load_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v)
    return os.environ["GEMINI_API_KEY"]


def speak(text: str, voice: str, dest: Path, key: str, tries: int = 4) -> None:
    """One line, one voice. Retries because the free tier rate-limits."""
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}
            },
        },
    }
    for attempt in range(tries):
        r = requests.post(ENDPOINT, headers={"x-goog-api-key": key,
                                             "Content-Type": "application/json"},
                          json=body, timeout=180)
        if r.status_code == 200:
            break
        if r.status_code in (429, 500, 503) and attempt < tries - 1:
            wait = 12 * (attempt + 1)
            print(f"      rate limit, {wait}s ruk rahe hain...", flush=True)
            time.sleep(wait)
            continue
        raise SystemExit(f"TTS fail {r.status_code}: {r.text[:300]}")

    parts = r.json()["candidates"][0]["content"]["parts"]
    blob = next(p.get("inlineData") or p.get("inline_data") for p in parts
                if p.get("inlineData") or p.get("inline_data"))
    audio = base64.b64decode(blob["data"])

    rate = 24000
    mime = blob.get("mimeType") or blob.get("mime_type") or ""
    for piece in mime.split(";"):
        if piece.strip().startswith("rate="):
            rate = int(piece.split("=")[1])

    # Some TTS models hand back a finished WAV, others raw PCM, and the
    # response does not reliably say which. Wrapping a WAV in a second
    # header plays its 44 header bytes as audio - a burst of noise at the
    # head of every chunk, which is exactly what shipped in two videos
    # before anyone listened closely. So: look at the bytes.
    if audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        dest.write_bytes(audio)
        return

    with wave.open(str(dest), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(audio)


def join(pieces: list[Path], dest: Path) -> None:
    inputs: list[str] = []
    chain: list[str] = []
    idx = 0
    for i, p in enumerate(pieces):
        inputs += ["-i", str(p)]
        chain.append(f"[{idx}:a]")
        idx += 1
        if i < len(pieces) - 1:
            inputs += ["-f", "lavfi", "-t", str(GAP_SECONDS),
                       "-i", "anullsrc=r=24000:cl=mono"]
            chain.append(f"[{idx}:a]")
            idx += 1

    warmth = (
        "aecho=0.85:0.9:40:0.18,"          # a small room, not a hall
        "equalizer=f=180:t=q:w=1:g=2,"     # a little chest in the voice
        "equalizer=f=3400:t=q:w=2:g=-2,"   # take the digital edge off
        "alimiter=limit=0.95"
    )
    cmd = ["ffmpeg", "-y", *inputs,
           "-filter_complex",
           "".join(chain) + f"concat=n={len(chain)}:v=0:a=1[cat];[cat]{warmth}[out]",
           "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k",
           "-ar", "44100", "-ac", "1", str(dest)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:\n" + r.stderr[-2000:])


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    preview = "--preview" in sys.argv
    engine = "edge" if "--edge" in sys.argv else "gemini"
    tone = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--tone=")),
                "default")
    if tone not in TONES:
        raise SystemExit(f"--tone must be one of: {', '.join(TONES)}")
    if not args:
        raise SystemExit(__doc__)

    video_id = args[0]
    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))

    key = load_key() if engine == "gemini" else ""
    names = {c.id: c.name for c in script.characters}
    suffix = "voice_parts" if engine == "gemini" else f"voice_parts_edge_{tone}"
    work = ROOT / "cache" / video_id / suffix
    work.mkdir(parents=True, exist_ok=True)

    beats = script.beats[:3] if preview else script.beats
    print(f"{script.title} - {len(beats)} lines\n")

    pieces = []
    for i, beat in enumerate(beats):
        who = names.get(beat.speaker, "Narrator")
        if engine == "gemini":
            voice = script.voices.get(beat.speaker, NARRATOR_VOICE)
            dest = work / f"line_{i:03d}.wav"
        else:
            v, rate, pitch = edge_settings(beat.speaker, tone)
            voice = f"{rate} {pitch}"
            dest = work / f"line_{i:03d}.mp3"

        if not dest.exists():
            print(f"  {i+1:2}/{len(beats)}  {who:12} [{voice}]", flush=True)
            if engine == "gemini":
                speak(beat.text, voice, dest, key)
                time.sleep(1.5)      # stay under the free-tier rate limit
            else:
                speak_edge(beat.text, beat.speaker, dest, tone)
        else:
            print(f"  {i+1:2}/{len(beats)}  {who:12} [{voice}]  (cached)", flush=True)
        pieces.append(dest)

    out = VOICE_DIR / (f"{video_id}_PREVIEW.mp3" if preview else f"{video_id}.mp3")
    VOICE_DIR.mkdir(exist_ok=True)
    join(pieces, out)
    print(f"\nban gaya -> {out}  ({duration(out):.1f}s)")
    if not preview:
        print("pipeline ab isi awaaz ko use karegi.")


if __name__ == "__main__":
    main()
