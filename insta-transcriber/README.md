# InstaScript — Instagram Video to Text

Ek clone of transcriptmagic.com/instagram-video-to-text: Instagram Reel / post / IGTV
link paste karo (ya video upload karo) → transcript milta hai, timestamps ke saath.
Copy, TXT, SRT, VTT download.

## Kaise kaam karta hai

1. **yt-dlp** Instagram link se sirf audio download karta hai (ffmpeg se mp3).
2. **faster-whisper** (open-source Whisper, local, free) audio ko text me badalta hai.
   Language auto-detect hoti hai (~100 languages, Hindi bhi).
3. **FastAPI** backend job chalata hai, frontend har second progress poll karta hai.

## Chalana

`Start.bat` double-click → browser me http://127.0.0.1:8800 khulega.

Manual:
```
py -3.12 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python app.py
```
ffmpeg PATH me hona chahiye. Pehli baar Whisper model (~460 MB for `small`) download hota hai.

## Settings (environment variables)

| Var | Default | Kya hai |
|---|---|---|
| `WHISPER_MODEL` | `small` | `tiny`/`base` = fast, `medium`/`large-v3` = zyada accurate (slow) |
| `INSTAGRAM_COOKIES` | – | Logged-in browser se export kiya `cookies.txt` path. Jab Instagram "login required" bole tab kaam aata hai |

## Production / public deploy ke liye

- Instagram server IPs ko jaldi rate-limit karta hai — cookies file ya residential proxy chahiye hoga.
- GPU server (CUDA) pe `device="auto"` khud GPU use karega — 10x fast.
- Ya local Whisper ki jagah koi API (OpenAI Whisper, Groq, Deepgram) use karo — sirf `transcribe()` function badalna hai.
- Jobs abhi memory me hain; multiple workers ke liye Redis/queue lagao.
