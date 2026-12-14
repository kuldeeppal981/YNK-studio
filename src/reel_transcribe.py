"""Instagram Reel (or any video file) -> transcript text.

yt-dlp pulls just the audio, ffmpeg squeezes it to small mono Opus, and
Groq's hosted Whisper turns it into text in a few seconds. The text then
goes into the "Naya script" box so it can become a script like any other.

    python src/reel_transcribe.py https://www.instagram.com/reel/...
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import requests

ROOT = Path(__file__).parent.parent
GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = os.environ.get("GROQ_MODEL", "whisper-large-v3-turbo")
INSTA_RE = re.compile(r"^https?://(www\.)?(instagram\.com|instagr\.am)/(reel|reels|p|tv)/", re.I)


def _groq_key() -> str:
    key = os.environ.get("GROQ_API_KEY", "").strip()
    env = ROOT / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("GROQ_API_KEY="):
                key = line.split("=", 1)[1].strip()
    if not key:
        raise RuntimeError("GROQ_API_KEY .env me nahi mila (free key: console.groq.com/keys).")
    return key


def _download(url: str, folder: Path) -> tuple[Path, str]:
    import yt_dlp

    opts = {
        "format": "bestaudio/best[acodec!=none]/best",
        "outtmpl": str(folder / "media.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
    except yt_dlp.utils.DownloadError as e:
        msg = str(e).lower()
        if any(w in msg for w in ("login", "private", "rate")):
            raise RuntimeError("Instagram ne download rok diya (private post / login chahiye). "
                               "Video file download karke upload karo.") from e
        raise RuntimeError(f"Download nahi hua: {e}") from e
    files = list(folder.glob("media.*"))
    if not files:
        raise RuntimeError("Download hua par file nahi mili.")
    caption = (info.get("description") or info.get("title") or "").strip()
    return files[0], caption


def _transcribe(media: Path, language: str | None) -> dict:
    small = media.with_name("upload.ogg")
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-i", str(media), "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "libopus", "-b:a", "24k", str(small)],
        capture_output=True,
    )
    if proc.returncode != 0:
        if b"does not contain any stream" in proc.stderr:
            raise RuntimeError("Is video me audio hi nahi hai.")
        raise RuntimeError("Video se audio nahi nikal paya.")

    data = {"model": GROQ_MODEL, "response_format": "verbose_json", "temperature": "0"}
    if language:
        data["language"] = language
    with small.open("rb") as f:
        r = requests.post(GROQ_URL, headers={"Authorization": f"Bearer {_groq_key()}"},
                          data=data, files={"file": (small.name, f, "audio/ogg")}, timeout=300)
    if r.status_code != 200:
        raise RuntimeError(f"Groq error {r.status_code}: {r.text[:200]}")
    body = r.json()
    segments = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"].strip()}
                for s in body.get("segments", []) if s["text"].strip()]
    return {
        "language": body.get("language") or language or "",
        "duration": round(body.get("duration") or 0, 1),
        "segments": segments,
        "text": " ".join(s["text"] for s in segments).strip(),
    }


def transcribe_reel(url: str = "", file_bytes: bytes | None = None, filename: str = "",
                    language: str | None = "hi") -> dict:
    """Either a Reel link or raw file bytes. Language defaults to Hindi
    since that's what the channel makes; pass None to auto-detect."""
    folder = Path(tempfile.mkdtemp(prefix="reel_"))
    try:
        caption = ""
        if url:
            if not INSTA_RE.match(url.strip()):
                raise RuntimeError("Ye Instagram Reel/post ka link nahi lag raha.")
            media, caption = _download(url.strip(), folder)
        elif file_bytes:
            media = folder / ("upload_src" + (Path(filename).suffix or ".mp4"))
            media.write_bytes(file_bytes)
        else:
            raise RuntimeError("Link ya file do.")
        result = _transcribe(media, language)
        if not result["text"]:
            raise RuntimeError("Video me koi bolne wali awaaz nahi mili.")
        result["caption"] = caption
        return result
    finally:
        shutil.rmtree(folder, ignore_errors=True)


if __name__ == "__main__":
    out = transcribe_reel(url=sys.argv[1])
    print(out["text"])
