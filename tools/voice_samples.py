"""Generates the same Hindi line through several voices so they can be
compared by ear, and writes them into cache/_voicetest/.

Two things are being compared at once:
  1. the engine  - Edge TTS (current) vs Gemini TTS
  2. the script  - romanised Hindi vs Devanagari, which changes how
     naturally a Hindi voice pronounces and phrases the line
"""
from __future__ import annotations

import asyncio
import base64
import os
import struct
import sys
import wave
from pathlib import Path

import requests

ROOT = Path(__file__).parent.parent
OUT = ROOT / "cache" / "_voicetest"

ROMAN = (
    "Office me Vikas, Rohit se nafrat karta tha. Baat tak nahi karta tha. "
    "Rohit ne kuch ajeeb kiya. Usne Vikas se ek chhoti si madad maang li."
)
DEVANAGARI = (
    "ऑफ़िस में विकास, रोहित से नफ़रत करता था। बात तक नहीं करता था। "
    "रोहित ने कुछ अजीब किया। उसने विकास से एक छोटी सी मदद माँग ली।"
)


def load_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v)
    return os.environ["GEMINI_API_KEY"]


# --------------------------------------------------------------------------
# Edge TTS (what the videos use today)
# --------------------------------------------------------------------------

async def _edge(text: str, voice: str, rate: str, dest: Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text, voice, rate=rate)
    with dest.open("wb") as fh:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                fh.write(chunk["data"])


def edge(text: str, voice: str, rate: str, name: str) -> None:
    dest = OUT / f"{name}.mp3"
    asyncio.run(_edge(text, voice, rate, dest))
    print(f"  {dest.name}")


# --------------------------------------------------------------------------
# Gemini TTS - returns raw PCM, so it needs a WAV header wrapped round it
# --------------------------------------------------------------------------

def gemini(text: str, voice: str, name: str, model: str = "gemini-2.5-flash-preview-tts") -> None:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    resp = requests.post(
        url,
        headers={"x-goog-api-key": load_key(), "Content-Type": "application/json"},
        json={
            "contents": [{"parts": [{"text": text}]}],
            "generationConfig": {
                "responseModalities": ["AUDIO"],
                "speechConfig": {
                    "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}
                },
            },
        },
        timeout=120,
    )
    if resp.status_code != 200:
        print(f"  {name}: FAILED {resp.status_code} {resp.text[:160]}")
        return

    parts = resp.json()["candidates"][0]["content"]["parts"]
    blob = next((p.get("inlineData") or p.get("inline_data")) for p in parts if p.get("inlineData") or p.get("inline_data"))
    pcm = base64.b64decode(blob["data"])

    # Gemini hands back signed 16-bit mono PCM; the rate is in the mime type.
    mime = blob.get("mimeType") or blob.get("mime_type") or ""
    rate = 24000
    for piece in mime.split(";"):
        if piece.strip().startswith("rate="):
            rate = int(piece.split("=")[1])

    dest = OUT / f"{name}.wav"
    with wave.open(str(dest), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    print(f"  {dest.name}")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for f in OUT.glob("*"):
        f.unlink()

    print("Edge TTS (abhi wali):")
    edge(ROMAN, "hi-IN-MadhurNeural", "+8%", "1_edge_madhur_ROMAN_abhi_wali")
    edge(DEVANAGARI, "hi-IN-MadhurNeural", "+8%", "2_edge_madhur_HINDI")
    edge(DEVANAGARI, "hi-IN-MadhurNeural", "+0%", "3_edge_madhur_HINDI_dheemi")
    edge(DEVANAGARI, "hi-IN-SwaraNeural", "+0%", "4_edge_swara_HINDI_female")

    print("Gemini TTS:")
    for voice in ("Charon", "Orus", "Puck", "Fenrir"):
        gemini(DEVANAGARI, voice, f"5_gemini_{voice}_HINDI")

    print(f"\nSab yahan hain: {OUT}")


if __name__ == "__main__":
    sys.exit(main())
