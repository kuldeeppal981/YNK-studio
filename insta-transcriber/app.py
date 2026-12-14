"""Instagram Video -> Text: paste a Reel/post link (or upload a file), get a transcript."""
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path

import numpy as np
import yt_dlp
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from faster_whisper import WhisperModel
from pydantic import BaseModel

BASE = Path(__file__).parent
WORK = Path(tempfile.gettempdir()) / "insta-transcriber"
WORK.mkdir(exist_ok=True)

# Whisper model size: tiny | base | small | medium | large-v3  (bigger = slower, more accurate)
MODEL_SIZE = os.getenv("WHISPER_MODEL", "small")
# cpu works everywhere; set to "cuda" only if NVIDIA CUDA 12 + cuDNN libraries are installed
DEVICE = os.getenv("WHISPER_DEVICE", "cpu")

# Load KEY=value pairs from .env next to this file (doesn't override real env vars)
_env = BASE / ".env"
if _env.exists():
    for line in _env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

# If set, transcription goes to Groq's hosted Whisper (seconds instead of minutes, free tier available)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "whisper-large-v3-turbo")
# Optional: Netscape cookies.txt exported from a logged-in browser, for login-walled posts
COOKIES_FILE = os.getenv("INSTAGRAM_COOKIES")
MAX_UPLOAD_MB = 200

INSTA_RE = re.compile(r"^https?://(www\.)?(instagram\.com|instagr\.am)/(reel|reels|p|tv|stories)/", re.I)

_model = None
_model_lock = threading.Lock()
_transcribe_lock = threading.Lock()  # one transcription at a time keeps CPU/RAM sane
jobs: dict[str, dict] = {}


def get_model() -> WhisperModel:
    global _model
    with _model_lock:
        if _model is None:
            _model = WhisperModel(MODEL_SIZE, device=DEVICE, compute_type="int8", cpu_threads=os.cpu_count() or 4)
        return _model


def update(job_id: str, **kw):
    jobs[job_id].update(kw)


def download_audio(url: str, job_id: str, folder: Path) -> tuple[Path, dict]:
    def hook(d):
        if d["status"] == "downloading" and d.get("total_bytes"):
            pct = d["downloaded_bytes"] / d["total_bytes"]
            update(job_id, progress=round(5 + pct * 25))

    opts = {
        "format": "bestaudio/best[acodec!=none]/best",
        "outtmpl": str(folder / "media.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "progress_hooks": [hook],
    }
    if COOKIES_FILE:
        opts["cookiefile"] = COOKIES_FILE
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    meta = {
        "title": info.get("title") or info.get("description", "")[:80] or "Instagram video",
        "uploader": info.get("uploader") or info.get("channel"),
        "thumbnail": info.get("thumbnail"),
        "duration": info.get("duration"),
    }
    files = list(folder.glob("media.*"))
    if not files:
        raise RuntimeError("Download finished but no media file was saved.")
    return files[0], meta  # ffmpeg decodes whatever container/codec Instagram served


def load_audio(path: Path) -> np.ndarray:
    """Decode any audio/video to 16 kHz mono float32 with ffmpeg (avoids PyAV version issues)."""
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
        capture_output=True,
    )
    if proc.returncode != 0:
        if b"does not contain any stream" in proc.stderr:
            raise ValueError("This video has no audio track, so there is nothing to transcribe.")
        raise RuntimeError("Could not read audio from this file: " + proc.stderr.decode(errors="ignore")[-300:])
    return np.frombuffer(proc.stdout, np.float32)


def transcribe_groq(audio: Path, job_id: str, language: str | None) -> dict:
    import requests

    update(job_id, status="transcribing", progress=40)
    # Re-encode to small 16 kHz mono Opus so even long videos stay under the API upload limit
    small = audio.with_name("upload.ogg")
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-y", "-i", str(audio), "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "libopus", "-b:a", "24k", str(small)],
        capture_output=True,
    )
    if proc.returncode != 0:
        if b"does not contain any stream" in proc.stderr:
            raise ValueError("This video has no audio track, so there is nothing to transcribe.")
        raise RuntimeError("Could not read audio from this file.")
    data = {"model": GROQ_MODEL, "response_format": "verbose_json", "temperature": "0"}
    if language:
        data["language"] = language
    with small.open("rb") as f:
        r = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}"},
            data=data, files={"file": (small.name, f, "audio/ogg")}, timeout=300,
        )
    if r.status_code != 200:
        raise RuntimeError(f"Groq API error {r.status_code}: {r.text[:300]}")
    body = r.json()
    segs = [{"start": round(s["start"], 2), "end": round(s["end"], 2), "text": s["text"].strip()}
            for s in body.get("segments", []) if s["text"].strip()]
    return {
        "language": body.get("language") or language or "?",
        "language_probability": None,
        "duration": round(body.get("duration") or (segs[-1]["end"] if segs else 0), 1),
        "segments": segs,
        "text": " ".join(s["text"] for s in segs).strip(),
    }


def transcribe(audio: Path, job_id: str, language: str | None) -> dict:
    if GROQ_API_KEY:
        return transcribe_groq(audio, job_id, language)
    update(job_id, status="loading_model", progress=32)
    samples = load_audio(audio)
    model = get_model()
    with _transcribe_lock:
        update(job_id, status="transcribing", progress=35)
        # beam_size=1 (greedy) is ~2-3x faster on CPU than beam search, with a small accuracy cost
        segments, info = model.transcribe(
            samples, language=language or None, vad_filter=True, beam_size=1
        )
        out = []
        for s in segments:  # generator: progress as segments stream in
            out.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()})
            if info.duration:
                update(job_id, progress=min(99, 35 + round(s.end / info.duration * 64)))
    return {
        "language": info.language,
        "language_probability": round(info.language_probability, 2),
        "duration": round(info.duration, 1),
        "segments": out,
        "text": " ".join(s["text"] for s in out).strip(),
    }


def run_job(job_id: str, url: str | None, upload: Path | None, language: str | None):
    folder = WORK / job_id
    folder.mkdir(exist_ok=True)
    try:
        meta = {}
        if url:
            update(job_id, status="downloading", progress=5)
            audio, meta = download_audio(url, job_id, folder)
        else:
            audio = upload
            meta = {"title": upload.name.split("_", 1)[-1]}
        result = transcribe(audio, job_id, language)
        update(job_id, status="done", progress=100, result={**meta, **result})
    except yt_dlp.utils.DownloadError as e:
        msg = str(e).replace("ERROR: ", "")
        if "login" in msg.lower() or "private" in msg.lower() or "rate" in msg.lower():
            msg = ("Instagram blocked the download (private post or login required). "
                   "Try a public Reel, upload the video file instead, or set INSTAGRAM_COOKIES.")
        update(job_id, status="error", error=msg)
    except ValueError as e:
        update(job_id, status="error", error=str(e))
    except Exception as e:  # noqa: BLE001 - surface any failure to the UI
        update(job_id, status="error", error=f"{type(e).__name__}: {e}")
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def new_job() -> str:
    job_id = uuid.uuid4().hex[:12]
    jobs[job_id] = {"id": job_id, "status": "queued", "progress": 0, "created": time.time()}
    # drop jobs older than an hour
    for jid in [j for j, v in jobs.items() if time.time() - v["created"] > 3600]:
        jobs.pop(jid, None)
    return job_id


app = FastAPI(title="Instagram Video to Text")

if not GROQ_API_KEY:
    # Load the local model in the background now so the first request doesn't wait for it
    threading.Thread(target=get_model, daemon=True).start()


class LinkRequest(BaseModel):
    url: str
    language: str | None = None


@app.post("/api/transcribe")
def transcribe_link(req: LinkRequest):
    url = req.url.strip()
    if not INSTA_RE.match(url):
        raise HTTPException(400, "Please paste a valid Instagram Reel / post / IGTV link.")
    job_id = new_job()
    threading.Thread(target=run_job, args=(job_id, url, None, req.language), daemon=True).start()
    return {"job_id": job_id}


@app.post("/api/upload")
async def transcribe_upload(file: UploadFile = File(...), language: str = Form("")):
    job_id = new_job()
    folder = WORK / job_id
    folder.mkdir(exist_ok=True)
    dest = folder / f"{job_id}_{Path(file.filename or 'video.mp4').name}"
    size = 0
    with dest.open("wb") as f:
        while chunk := await file.read(1 << 20):
            size += len(chunk)
            if size > MAX_UPLOAD_MB << 20:
                shutil.rmtree(folder, ignore_errors=True)
                jobs.pop(job_id, None)
                raise HTTPException(413, f"File too large (max {MAX_UPLOAD_MB} MB).")
            f.write(chunk)
    threading.Thread(target=run_job, args=(job_id, None, dest, language or None), daemon=True).start()
    return {"job_id": job_id}


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    if job_id not in jobs:
        raise HTTPException(404, "Job not found")
    return jobs[job_id]


@app.get("/")
def index():
    return FileResponse(BASE / "static" / "index.html")


app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8800)
