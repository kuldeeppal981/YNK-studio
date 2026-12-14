"""Speaks a whole single-narrator script in a few Gemini TTS requests.

make_voices.py sends one request per beat, because a script where two
characters argue needs each line in its own voice. A narrated story has
only one voice, so splitting it costs a request per beat for nothing -
and the free tier allows roughly a dozen a day, which a twenty-beat
story blows straight through.

Sending several beats at once also reads better: the model carries its
own rhythm across the sentences instead of restarting cold on each one.

Usage:
    python tools/make_narration.py kuldhara
    python tools/make_narration.py kuldhara --tone=horror
    python tools/make_narration.py kuldhara --voice=Charon --model=2.5
    python tools/make_narration.py kuldhara --pace=6.5
    python tools/make_narration.py kuldhara --wps=2.7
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

MODELS = {
    "3.8": "gemini-3.8-flash-tts",
    "3.1": "gemini-3.1-flash-tts-preview",
    "2.5": "gemini-2.5-flash-preview-tts",
}

# What the model is told about delivery. The text itself is never changed -
# only how it is read.
#
# These stay deliberately plain. Asking Gemini for a mood costs pace: a
# prompt describing a horror storyteller read the same five beats in 55s
# that a plain prompt read in 40s, and it ignored being told to stay
# brisk. So the mood comes from the voice, the pictures and the music,
# and the pace is set afterwards by PACE below, where it is measurable.
TONES = {
    "default": "",
    "low": "Read this clearly and naturally, in a low serious register.",
    "warm": "Read this clearly and warmly, like explaining something "
            "interesting to a friend.",
}

# Seconds of narration per beat to aim for. One beat is one Google Flow
# clip, and a Flow clip is 8 seconds - past that the picture freezes on
# its last frame while the voice carries on. 7.0 leaves a second of room.
PACE = 7.0

# How far the tempo may be stretched to reach that. Beyond this the voice
# starts to sound hurried, and the honest answer is that the script has
# too many words, not that the audio needs squeezing harder.
MAX_TEMPO = 1.30

# How far it may be slowed. A reflective script read at the model's own
# speed can run too brisk to land - the viewer needs a beat to feel the
# line, not just hear it. Below this the voice starts to drag and sound
# sedated, so the floor is a real limit rather than a suggestion.
MIN_TEMPO = 0.80

# Gemini stops generating well before a two-minute story is done, so the
# script goes up in chunks of a few beats and the pieces are joined. Still
# a handful of requests instead of one per beat.
# Only tried when --fallback is passed. They speak the same named
# voices, but not identically: one of them read a story at 2.33 words a
# second where the usual model reads 2.66, and the retime needed to pull
# that back into length changed how the narration sounded. A narration
# half in one model and half in another is worse than one that waits a
# day, so by default it waits.
FALLBACKS = [
    "gemini-3.1-flash-tts-preview",
    "gemini-2.5-flash-preview-tts",
    "gemini-3.8-flash-lite-tts",
    "gemini-2.5-pro-preview-tts",
]

BEATS_PER_CHUNK = 5
GAP_SECONDS = 0.28      # between chunks, where a beat boundary falls


def load_key() -> str:
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k, v)
    return os.environ["GEMINI_API_KEY"]


def _blob_from(resp):
    """The inline audio part of a response, if it has one."""
    for cand in resp.json().get("candidates", []):
        for part in cand.get("content", {}).get("parts", []):
            blob = part.get("inlineData") or part.get("inline_data")
            if blob and blob.get("data"):
                return blob
    return None


def _audio_from(resp):
    blob = _blob_from(resp)
    return base64.b64decode(blob["data"]) if blob else None


def _why_empty(resp) -> str:
    """What the API said instead of giving us audio."""
    j = resp.json()
    reasons = [c.get("finishReason") for c in j.get("candidates", [])
               if c.get("finishReason")]
    blocked = j.get("promptFeedback", {}).get("blockReason")
    return blocked or (reasons[0] if reasons else "wajah nahi batayi")


def speak(text: str, voice: str, model: str, style: str,
          dest: Path, key: str, tries: int = 4) -> None:
    endpoint = (f"https://generativelanguage.googleapis.com/v1beta/"
                f"models/{model}:generateContent")
    # The style goes in systemInstruction, never in the content. Prefixed
    # to the text, the model read it out: three chunks of this story came
    # back opening with a spoken "Read this clearly and naturally" before
    # the narration started.
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}
            },
        },
    }
    if style:
        body["systemInstruction"] = {"parts": [{"text": style}]}
    # The free tier counts requests per model per day, so a model that is
    # spent still leaves the others untouched. A long story would
    # otherwise stop half-told and wait for tomorrow.
    queue = [model]
    if "--fallback" in sys.argv:
        queue += [m for m in FALLBACKS if m != model]
    r = None
    for which in queue:
        endpoint = (f"https://generativelanguage.googleapis.com/v1beta/"
                    f"models/{which}:generateContent")
        for attempt in range(tries):
            r = requests.post(endpoint,
                              headers={"x-goog-api-key": key,
                                       "Content-Type": "application/json"},
                              json=body, timeout=300)
            if r.status_code == 200:
                break
            # A 429 is usually the per-minute window, not the day's
            # quota - four chunks of this story went through and the
            # fifth was refused seconds later. Waiting out the window
            # costs a minute; giving up costs the rest of the script.
            if r.status_code == 429 and attempt < tries - 1:
                wait = 70 * (attempt + 1)
                print(f"      429 (rate limit), {wait}s ruk rahe hain...",
                      flush=True)
                time.sleep(wait)
                continue
            if r.status_code in (500, 503) and attempt < tries - 1:
                wait = 15 * (attempt + 1)
                print(f"      {r.status_code}, {wait}s ruk rahe hain...",
                      flush=True)
                time.sleep(wait)
                continue
            break
        if r.status_code == 200:
            # A 200 is not proof of audio. A refusal comes back with the
            # same status and a candidate that carries a finishReason
            # instead of content, which used to crash on a KeyError and
            # lose the whole run. Treat it as this model declining, and
            # let the next one try.
            audio = _audio_from(r)
            if audio is None:
                why = _why_empty(r)
                print(f"      {which} ne audio nahi diya ({why})", flush=True)
                continue
            if which != model:
                print(f"      {model} ki quota khatam - {which} se bana rahe hain",
                      flush=True)
            break
        if r.status_code != 429:
            raise SystemExit(f"TTS fail {r.status_code}: {r.text[:400]}")
    else:
        extra = ("" if "--fallback" in sys.argv else
                 chr(10) + "Doosre Google models se poora karna ho to "
                 "--fallback laga kar chalayein - par wo thoda alag "
                 "sunai dega.")
        raise SystemExit(f"{model} se audio nahi mila - ya to aaj ki quota "
                         f"khatam hai, ya text reject ho raha hai. Jo chunks "
                         f"ban chuke hain wo cache me hain aur dobara nahi "
                         f"banenge.{extra}")

    rate = 24000
    blob = _blob_from(r)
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

    warmth = ("aecho=0.85:0.9:40:0.18,"
              "equalizer=f=180:t=q:w=1:g=2,"
              "equalizer=f=3400:t=q:w=2:g=-2,"
              "alimiter=limit=0.95")
    cmd = ["ffmpeg", "-y", "-v", "error", *inputs,
           "-filter_complex",
           "".join(chain) + f"concat=n={len(chain)}:v=0:a=1[cat];[cat]{warmth}[out]",
           "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k",
           "-ar", "44100", "-ac", "1", str(dest)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg fail:" + chr(10) + r.stderr[-2000:])


def retime(src: Path, dest: Path, beats: int, pace: float,
           words: int = 0, wps: float = 0.0) -> float:
    """Sets the narration's speed, either to fit or to feel right.

    atempo resamples in the time domain, so the voice keeps its pitch and
    only its speed changes - which is what separates this from asking the
    model to read faster and getting a chipmunk.

    Two reasons to touch the speed. Squeezing a long beat into a Flow
    clip is the old one, and only applies when the shots are Flow video.
    Setting a reading pace is the other: the model picks its own, and the
    one it picked is not always the one the story wants. A target in
    words per second is the honest control, because that is the thing
    that was measured.
    """
    if wps and words:
        # atempo=T divides the length by T, so the words-per-second
        # comes out multiplied by T. The target is therefore the ratio
        # the other way round - the obvious arrangement reads faster
        # when asked to slow down.
        tempo = wps / (words / duration(src))
        tempo = max(MIN_TEMPO, min(tempo, MAX_TEMPO))
    else:
        per_beat = duration(src) / beats
        tempo = min(per_beat / pace, MAX_TEMPO) if per_beat > pace else 1.0

    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(src)]
    if abs(tempo - 1.0) > 0.001:
        cmd += ["-af", f"atempo={tempo:.4f}"]
    cmd += ["-c:a", "libmp3lame", "-b:a", "192k", "-ar", "44100", "-ac", "1",
            str(dest)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("ffmpeg retime fail:" + chr(10) + r.stderr[-2000:])
    return tempo


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True).stdout.strip()
    return float(out) if out else 0.0


def flag(name: str, default: str) -> str:
    return next((a.split("=", 1)[1] for a in sys.argv
                 if a.startswith("--" + name + "=")), default)


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        raise SystemExit(__doc__)

    video_id = args[0]
    tone = flag("tone", "default")
    voice = flag("voice", "Charon")
    pace = float(flag("pace", str(PACE)))
    wps = float(flag("wps", "0"))
    model = MODELS.get(flag("model", "3.8"), MODELS["3.8"])
    if tone not in TONES:
        raise SystemExit("--tone must be one of: " + ", ".join(TONES))

    script = Script.from_dict(json.loads(
        (ROOT / "queue" / f"{video_id}.json").read_text(encoding="utf-8")))

    speakers = {b.speaker for b in script.beats if b.speaker}
    if speakers:
        raise SystemExit(
            f"Is script me {len(speakers)} character bolte hain "
            f"({', '.join(sorted(speakers))}). Narration ek awaaz ke liye hai."
            + chr(10) + f"Uske liye: python tools/make_voices.py {video_id}")

    key = load_key()
    work = ROOT / "cache" / video_id / f"narration_{tone}"
    work.mkdir(parents=True, exist_ok=True)

    chunks = [script.beats[i:i + BEATS_PER_CHUNK]
              for i in range(0, len(script.beats), BEATS_PER_CHUNK)]
    words = sum(len(b.text.split()) for b in script.beats)
    print(f"{script.title}")
    print(f"{len(script.beats)} beats, {words} words, {len(chunks)} requests  "
          f"[{voice} / {model} / {tone}]")
    print("")

    pieces = []
    for i, chunk in enumerate(chunks):
        dest = work / f"chunk_{i:02d}.wav"
        first = i * BEATS_PER_CHUNK + 1
        span = f"beat {first}-{first + len(chunk) - 1}"
        # A blank line between beats is what the model reads as a
        # paragraph break, which is the pause we want at a beat edge.
        body = (chr(10) + chr(10)).join(b.text for b in chunk)
        # The cache is keyed by position alone, so a rewritten script
        # would find chunk_00.wav sitting there and reuse a reading of
        # words that are no longer in the script. Keeping the text next
        # to the audio is what lets the cache tell the two apart.
        stamp = dest.with_suffix(".txt")
        fresh = (dest.exists() and stamp.exists()
                 and stamp.read_text(encoding="utf-8") == body)
        if fresh:
            print(f"  {i+1}/{len(chunks)}  {span:14} (cached)", flush=True)
        else:
            if dest.exists():
                print(f"  {i+1}/{len(chunks)}  {span:14} (script badla - "
                      f"dobara)", flush=True)
            else:
                print(f"  {i+1}/{len(chunks)}  {span:14} ...", flush=True)
            speak(body, voice, model, TONES[tone], dest, key)
            stamp.write_text(body, encoding="utf-8")
            print(f"      {duration(dest):.1f}s", flush=True)
            time.sleep(2)
        pieces.append(dest)

    out = ROOT / "voiceover" / f"{video_id}.mp3"
    out.parent.mkdir(exist_ok=True)
    raw = work / "joined.mp3"
    join(pieces, raw)

    tempo = retime(raw, out, len(script.beats), pace, words, wps)
    if abs(tempo - 1.0) > 0.001:
        print("")
        print(f"{words / duration(raw):.2f} words/sec padha gaya -> "
              f"tempo {tempo:.3f}x (pitch wahi rehti hai)")

    total = duration(out)
    print("")
    print(f"ban gaya -> {out}  ({total:.1f}s = {int(total//60)}:{int(total%60):02d})")
    print(f"{words / total:.2f} words/sec, "
          f"{total / len(script.beats):.1f}s per beat average")
    if total > 175:
        print("WARNING: Shorts ki limit 3 minute hai - ye uske kareeb hai.")
    if total / len(script.beats) > 8:
        print("WARNING: average beat 8s se lamba hai - Flow clip ke baahar "
              "jaayega aur picture freeze hogi. Script me words kam karein.")


if __name__ == "__main__":
    main()
