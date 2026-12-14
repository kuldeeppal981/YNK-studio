"""Word-level timings for a voiceover the pipeline did not synthesise.

Edge TTS reports exactly when it speaks each word, which is what drives
the karaoke captions. An MP3 downloaded from ElevenLabs (or anywhere
else) carries no such information, so the words are recovered by
listening to the audio with Whisper instead.

Runs in the tools venv, which is where torch and faster-whisper live.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
TOOLS_PYTHON = ROOT / "tools" / "ComfyUI" / ".venv" / "Scripts" / "python.exe"

# "small" is the practical choice: it runs in a couple of minutes on the
# CPU, and with the VAD filter off it already hears enough of the Hindi
# to place captions correctly. "medium" is more accurate but far slower
# here, since ctranslate2 falls back to CPU on this machine.
MODEL_SIZE = "small"


class AlignError(RuntimeError):
    pass


# The transcription itself runs in a subprocess so the main pipeline
# never has to import torch.
_WORKER = r'''
import json, os, sys
from pathlib import Path

# ctranslate2 needs cuDNN, which isn't on PATH - but torch ships its own
# copy, so pointing at that is what makes GPU transcription possible.
torch_lib = Path(sys.prefix) / "Lib" / "site-packages" / "torch" / "lib"
if torch_lib.exists():
    os.add_dll_directory(str(torch_lib))

from faster_whisper import WhisperModel

audio, model_size, device, out_path = sys.argv[1:5]
compute = "float16" if device == "cuda" else "int8"
model = WhisperModel(model_size, device=device, compute_type=compute)

# vad_filter silently drops passages it mistakes for silence - it once
# swallowed 30s of quiet narration - so the whole track is transcribed.
segments, _info = model.transcribe(
    audio,
    language="hi",
    word_timestamps=True,
    vad_filter=False,
    beam_size=5,
)

words = []
for seg in segments:
    for w in (seg.words or []):
        text = w.word.strip()
        if text:
            words.append({"text": text, "start": w.start, "end": w.end})

# Devanagari cannot survive Windows' default console encoding, so the
# result goes to a UTF-8 file rather than through stdout.
with open(out_path, "w", encoding="utf-8") as fh:
    json.dump(words, fh, ensure_ascii=False)
'''


def transcribe_words(audio_path: Path, device: str = "cuda") -> list[dict]:
    """Returns [{text, start, end}, ...] for every word heard in the file."""
    if not TOOLS_PYTHON.exists():
        raise AlignError(
            f"Whisper wala Python nahi mila: {TOOLS_PYTHON}\n"
            "tools/ComfyUI/.venv setup kiye bina custom voice align nahi ho sakta."
        )

    out_file = audio_path.parent / f".{audio_path.stem}.words.json"
    proc = subprocess.run(
        [str(TOOLS_PYTHON), "-c", _WORKER, str(audio_path), MODEL_SIZE, device, str(out_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        # A machine without a working GPU should still be able to align.
        if device == "cuda":
            print("       (GPU se nahi hua, CPU pe try kar rahe hain - dheema hoga)")
            return transcribe_words(audio_path, device="cpu")
        raise AlignError(f"Whisper fail hua:\n{proc.stderr[-2000:]}")

    try:
        words = json.loads(out_file.read_text(encoding="utf-8"))
    except Exception as e:
        raise AlignError(f"Whisper ka output padha nahi gaya: {e}") from e
    finally:
        out_file.unlink(missing_ok=True)

    if not words:
        raise AlignError("Audio me koi shabd sunai nahi diya - file sahi hai?")
    return words


def align(audio_path: Path, cache_path: Path | None = None) -> list[dict]:
    """Same as transcribe_words, but remembers the result so re-rendering
    the same video doesn't pay for transcription twice."""
    if cache_path and cache_path.exists():
        try:
            return json.loads(cache_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    words = transcribe_words(audio_path)
    if cache_path:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
    return words


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python src/align.py <audio file>")
        raise SystemExit(1)
    for w in transcribe_words(Path(sys.argv[1])):
        print(f"{w['start']:6.2f} - {w['end']:6.2f}  {w['text']}")
