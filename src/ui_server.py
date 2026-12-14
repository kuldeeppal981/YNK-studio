"""Local control panel for the Shorts pipeline.

Runs on http://localhost:8765 - lists scripts, walks you through the
manual image-generation steps (copy prompt -> paste image back), and
kicks off the render. Stdlib only, no Flask dependency.
"""
from __future__ import annotations

import base64
import io
import json
import subprocess
import os
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parent))

import gemini_images as gi
from schema import Script

ROOT = Path(__file__).parent.parent
UI_DIR = ROOT / "ui"
QUEUE_DIR = ROOT / "queue"
CACHE_DIR = ROOT / "cache"
OUTPUT_DIR = ROOT / "output"
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
PORT = 8765

# video_id -> {"log": [str], "running": bool, "returncode": int | None}
RENDER_JOBS: dict[str, dict] = {}


# --------------------------------------------------------------------------
# script inspection
# --------------------------------------------------------------------------

def load_script(path: Path) -> Script:
    return Script.from_dict(json.loads(path.read_text(encoding="utf-8")))


def character_prompt(char, style: str = "") -> str:
    return (
        f"{style or gi.STYLE_GUIDE}\n\n"
        "Character reference sheet, single character, full body, "
        "neutral standing pose, plain light-grey background, front-facing, "
        "clearly visible face and outfit so this exact design can be "
        "reused consistently in later illustrations.\n\n"
        f"Character: {char.description}"
    )


def spoken_note(beat, speaker_name: str) -> str:
    """Names the character who is mid-sentence and quotes the line.

    Without it a two-character scene comes back with both of them
    standing about calmly, or the wrong one doing the talking.
    """
    if not speaker_name:
        return ""
    return (
        f"\n\nSPEAKING: {speaker_name} is the one talking in this shot - draw "
        f"their mouth open mid-word and their expression matching the line "
        f"below. Anyone else in frame is reacting or listening, mouth closed.\n"
        f'The line being spoken: "{beat.text}"'
    )


def scene_prompt(beat, char_names: list[str], style: str = "",
                 speaker_name: str = "") -> str:
    ref_note = ""
    if char_names:
        ref_note = (
            "Use the attached reference image(s) as the exact visual design "
            "for the matching character(s) - same face, same outfit, same "
            "colours. Keep identity 100% consistent with the reference; only "
            "pose, expression and setting change.\n\n"
        )
    return (f"{style or gi.STYLE_GUIDE}\n\n{ref_note}Scene: {beat.scene}"
            + spoken_note(beat, speaker_name))


def setup_prompt(script) -> str:
    """Pasted once at the top of a Gemini chat. After this the model holds
    the style and the cast in context, so each scene only needs one line
    instead of the whole boilerplate again."""
    lines = [
        "Main ek Hindi YouTube Short ke liye illustrations bana raha hoon.",
        "",
        "STYLE (har image me bilkul same rakhna):",
        script.style or gi.STYLE_GUIDE,
    ]
    if script.characters:
        lines += ["", "CHARACTERS (inki shakal, kapde aur rang har image me same rehne chahiye):"]
        for c in script.characters:
            lines.append(f"- {c.name}: {c.description}")
        lines += [
            "",
            "Main in characters ki reference images attach kar raha hoon - "
            "inhi ko exactly follow karna.",
        ]
    lines += [
        "",
        "Ab main tumhe scenes bataunga. Har scene ka ek alag VERTICAL 9:16 image banao, "
        "isi style aur inhi characters ke saath. Image me koi text, caption ya watermark "
        "mat likhna. Bas 'ok' bolo, main scenes bhejta hoon.",
    ]
    return chr(10).join(lines)


def batch_prompt(script, beats: list[dict], start: int, count: int) -> str:
    """A handful of scenes in one message - fewer round trips than one
    scene at a time, while the chat still holds the style context."""
    chunk = beats[start:start + count]
    lines = [
        f"Ye {len(chunk)} scenes banao. Har ek ka ALAG image, vertical 9:16, "
        f"wahi style aur wahi characters:",
        "",
    ]
    for b in chunk:
        who = f"  [is scene me: {', '.join(b['characters'])}]" if b["characters"] else "  [koi character nahi]"
        lines.append(f"{b['index'] + 1}) {b['scene']}")
        lines.append(who)
        lines.append("")
    return chr(10).join(lines)


def script_detail(path: Path) -> dict:
    script = load_script(path)
    work = CACHE_DIR / script.video_id
    cmap = script.character_map()

    characters = []
    for char in script.characters:
        img = work / "characters" / f"{char.id}.png"
        characters.append({
            "key": char.id,
            "name": char.name,
            "description": char.description,
            "prompt": character_prompt(char, script.style),
            "path": str(img),
            "done": img.exists(),
        })

    beats = []
    for i, beat in enumerate(script.beats):
        img = work / "scenes" / f"beat_{i:03d}.png"
        names = [cmap[c].name for c in beat.characters if c in cmap]
        speaker_name = cmap[beat.speaker].name if beat.speaker in cmap else ""
        cast_descriptions = {c.name: c.description for c in script.characters}
        motion = find_motion(script.video_id, f"{i:03d}")
        beats.append({
            "key": f"{i:03d}",
            "index": i,
            "text": beat.text,
            "scene": beat.scene,
            "characters": names,
            "speaker": speaker_name,
            "character_ids": [c for c in beat.characters if c in cmap],
            "prompt": scene_prompt(beat, names, script.style, speaker_name),
            "flow_prompt": flow_prompt(beat, names, script.style, speaker_name,
                                       cast=cast_descriptions),
            "path": str(img),
            "done": img.exists(),
            "motion": bool(motion),
            "motion_path": str(motion) if motion else "",
        })

    out_dir = OUTPUT_DIR / script.video_id
    out_video = out_dir / f"{script.video_id}.mp4"
    meta_file = out_dir / f"{script.video_id}.txt"
    mode = get_mode(script.video_id)

    # In motion mode a beat counts as done when its Flow clip lands; the
    # still image is not needed at all.
    beat_done = sum(b["motion"] for b in beats) if mode == "motion" else sum(b["done"] for b in beats)
    done_count = sum(c["done"] for c in characters) + beat_done
    return {
        "video_id": script.video_id,
        "title": script.title,
        "niche": script.niche,
        "mode": mode,
        "script_path": str(path),
        "word_count": script.word_count(),
        "est_seconds": script.estimated_seconds(),
        "setup_prompt": setup_prompt(script),
        "batches": [
            {
                "from": i + 1,
                "to": min(i + 4, len(beats)),
                "prompt": batch_prompt(script, beats, i, 4),
            }
            for i in range(0, len(beats), 4)
        ],
        "characters": characters,
        "beats": beats,
        "total_images": len(characters) + len(beats),
        "done_images": done_count,
        "yt_title": script.yt_title,
        "yt_description": script.yt_description,
        "ig_caption": script.ig_caption,
        "hashtags": script.hashtags,
        "motion_count": sum(1 for b in beats if b["motion"]),
        "voiceover": (lambda v: {
            "name": v.name,
            "seconds": audio_seconds(v),
        } if v else None)(find_voiceover(script.video_id)),
        "outro": (ROOT / "assets" / "outro.mp4").exists(),
        "rendered": out_video.exists(),
        "output_path": str(out_video) if out_video.exists() else "",
        "metadata": meta_file.read_text(encoding="utf-8") if meta_file.exists() else "",
    }


def list_scripts() -> list[dict]:
    items = []
    for path in sorted(QUEUE_DIR.glob("*.json")):
        try:
            d = script_detail(path)
        except Exception as e:  # a half-written script shouldn't kill the list
            items.append({"video_id": path.stem, "title": f"(invalid: {e})", "broken": True})
            continue
        items.append({
            "video_id": d["video_id"],
            "title": d["title"],
            "niche": d["niche"],
            "mode": d["mode"],
            "est_seconds": d["est_seconds"],
            "total_images": d["total_images"],
            "done_images": d["done_images"],
            "rendered": d["rendered"],
        })
    return items


# --------------------------------------------------------------------------
# image saving
# --------------------------------------------------------------------------

MOTION_SUFFIXES = (".mp4", ".mov", ".webm", ".m4v")


def find_motion(video_id: str, key: str) -> Path | None:
    for suffix in MOTION_SUFFIXES:
        p = CACHE_DIR / video_id / "scenes" / f"beat_{key}{suffix}"
        if p.exists():
            return p
    return None


def motion_prompt(beat) -> str:
    """Prompt for Flow/Veo. The still is supplied as the starting frame,
    so this only has to describe the movement, not the scene again."""
    return (
        "Animate this image with subtle, natural motion. "
        "Keep the exact same characters, art style, colours and composition "
        "as the starting frame - this is one shot of a 2D cartoon story, not "
        "a redraw. Slow cinematic camera push-in, gentle character movement "
        "(breathing, small gesture, blink), subtle ambient motion in the "
        "background. No text or captions in the video. No scene change, no cut."
        "\n\n"
        f"Moment being shown: {beat.scene}"
    )


MODES = ("still", "motion")


def slugify(title: str) -> str:
    keep = [c.lower() if c.isalnum() else "_" for c in title.strip()]
    slug = "".join(keep).strip("_")
    while "__" in slug:
        slug = slug.replace("__", "_")
    return slug[:48] or "script"


def split_into_beats(text: str, words_per_beat: int = 22) -> list[dict]:
    """Chop a plain Hindi narration into beat-sized chunks.

    Sentences are kept whole and grouped until a chunk is long enough,
    so a beat never begins mid-thought. Scene descriptions are left
    empty for whoever fills in the art direction afterwards.
    """
    import re

    sentences = [x.strip() for x in re.split(r"(?<=[।?!.])\s+", text) if x.strip()]
    beats, current = [], []
    for sentence in sentences:
        current.append(sentence)
        if sum(len(c.split()) for c in current) >= words_per_beat:
            beats.append(" ".join(current))
            current = []
    if current:
        if beats and sum(len(c.split()) for c in current) < 6:
            beats[-1] += " " + " ".join(current)   # don't leave a stub beat
        else:
            beats.append(" ".join(current))

    return [{"text": b, "scene": "", "characters": []} for b in beats]


def create_script(payload: dict) -> dict:
    """Saves a new script into queue/ - either a full JSON pasted in, or
    plain narration text that gets split into empty beats."""
    kind = payload.get("kind", "text")
    raw = (payload.get("content") or "").strip()
    if not raw:
        return {"ok": False, "error": "Kuch paste to karo."}

    if kind == "json":
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            return {"ok": False, "error": f"JSON galat hai: {e}"}
        if "beats" not in data:
            return {"ok": False, "error": "JSON me 'beats' nahi mila."}
        data.setdefault("video_id", slugify(data.get("title", "script")))
        data.setdefault("title", data["video_id"])
    else:
        title = (payload.get("title") or "").strip()
        if not title:
            return {"ok": False, "error": "Title daalo."}
        data = {
            "video_id": slugify(title),
            "title": title,
            "niche": "facts",
            "characters": [],
            "beats": split_into_beats(raw),
            "yt_title": title,
            "yt_description": "",
            "hashtags": ["#shorts"],
        }

    dest = QUEUE_DIR / f"{data['video_id']}.json"
    if dest.exists():
        return {"ok": False, "error": f"'{data['video_id']}' pehle se hai. Title badlo."}

    QUEUE_DIR.mkdir(exist_ok=True)
    dest.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"ok": True, "video_id": data["video_id"], "beats": len(data["beats"])}


def get_mode(video_id: str) -> str:
    """Which production style this video uses. Empty until the user picks,
    so the UI can ask once instead of showing both flows at the same time."""
    f = CACHE_DIR / video_id / "mode.txt"
    if f.exists():
        m = f.read_text(encoding="utf-8").strip()
        if m in MODES:
            return m
    return ""


def set_mode(video_id: str, mode: str) -> dict:
    if mode == "reset":  # sends the user back to the picker
        f = CACHE_DIR / video_id / "mode.txt"
        if f.exists():
            f.unlink()
        return {"ok": True, "mode": ""}
    if mode not in MODES:
        return {"ok": False, "error": f"unknown mode: {mode}"}
    f = CACHE_DIR / video_id / "mode.txt"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(mode, encoding="utf-8")
    return {"ok": True, "mode": mode}


FLOW_MOTION_NOTE = (
    "One continuous shot, no cuts, no scene change. Slow cinematic camera "
    "movement with natural character motion (subtle gestures, expression "
    "change, blinking). No on-screen text, captions or watermark."
)


def flow_prompt(beat, char_names: list[str], style: str = "",
                speaker_name: str = "", cast: dict | None = None) -> str:
    """Prompt for Google Flow / Veo: the shot, its motion, and who is in it.

    The cast is spelled out in the text. Asking Flow to match "the
    attached reference" asks for something that was never attached when
    the prompt is typed rather than sent with files, and the model then
    invents a new person for each shot - which is how a story's own
    character stops being recognisable halfway through it.
    """
    ref_note = ""
    if char_names:
        described = [cast[n] for n in char_names if n in (cast or {})]
        if described:
            ref_note = (
                "The character(s) in this shot, drawn exactly to this "
                "description every time:\n"
                + "\n".join(f"- {d}" for d in described)
                + "\n\nKeep their face, hair, clothes and colours identical "
                  "to this in every shot.\n\n"
            )
        else:
            ref_note = (
                f"Keep {', '.join(char_names)} identical in every shot - "
                "same face, same outfit, same colours.\n\n"
            )
    look = style or (
        "Flat 2D cartoon animation, bold clean black outlines, flat colour "
        "fills, vertical 9:16 format."
    )
    return (f"{look}\n\n{FLOW_MOTION_NOTE}\n\n{ref_note}Shot: {beat.scene}"
            + spoken_note(beat, speaker_name))


VOICE_SUFFIXES = (".mp3", ".wav", ".m4a", ".ogg", ".flac")


def find_voiceover(video_id: str) -> Path | None:
    folder = ROOT / "voiceover"
    for suffix in VOICE_SUFFIXES:
        candidate = folder / f"{video_id}{suffix}"
        if candidate.exists():
            return candidate
    return None


def audio_seconds(path: Path) -> float:
    """Duration via ffprobe - worth showing so a wrong file is obvious."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True, timeout=30,
        )
        return round(float(out.stdout.strip()), 1)
    except Exception:
        return 0.0


def _crop_percent() -> float:
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
        return float(cfg.get("images", {}).get("crop_bottom_percent", 0))
    except Exception:
        return 0.0


def _image_path(video_id: str, kind: str, key: str) -> Path:
    if kind == "character":
        return CACHE_DIR / video_id / "characters" / f"{key}.png"
    return CACHE_DIR / video_id / "scenes" / f"beat_{key}.png"


def save_image(video_id: str, kind: str, key: str, data_url: str) -> dict:
    header, _, encoded = data_url.partition(",")
    raw = base64.b64decode(encoded or header)

    # A motion clip lands next to the still as beat_NNN.mp4 and takes
    # priority at render time; the still stays as a fallback.
    if kind == "motion":
        target = CACHE_DIR / video_id / "scenes" / f"beat_{key}.mp4"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        return {"ok": True, "path": str(target), "size": f"{len(raw)//1024} KB", "kind": "motion"}

    target = _image_path(video_id, kind, key)
    target.parent.mkdir(parents=True, exist_ok=True)

    # Normalise whatever the browser handed us (png/jpeg/webp) into PNG,
    # and shave off the strip where Gemini stamps its own logo so it
    # never reaches the finished video.
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(raw)).convert("RGB")
        before = f"{img.width}x{img.height}"

        pct = _crop_percent()
        if pct > 0:
            keep = int(img.height * (1 - pct / 100))
            img = img.crop((0, 0, img.width, keep))

        img.save(target, "PNG")
        size = f"{before} -> {img.width}x{img.height}" if pct else before
    except Exception:
        target.write_bytes(raw)
        size = "unknown"
    return {"ok": True, "path": str(target), "size": size}


def delete_image(video_id: str, kind: str, key: str) -> dict:
    if kind == "motion":
        clip = find_motion(video_id, key)
        if clip:
            clip.unlink()
        return {"ok": True}
    target = _image_path(video_id, kind, key)
    if target.exists():
        target.unlink()
    return {"ok": True}


# --------------------------------------------------------------------------
# render job
# --------------------------------------------------------------------------

def start_render(video_id: str, script_path: str) -> dict:
    existing = RENDER_JOBS.get(video_id)
    if existing and existing["running"]:
        return {"ok": False, "error": "Render already chal raha hai."}

    RENDER_JOBS[video_id] = {"log": [], "running": True, "returncode": None}

    def worker():
        job = RENDER_JOBS[video_id]
        try:
            proc = subprocess.Popen(
                # -u keeps the child unbuffered so the UI can stream progress
                [str(PYTHON), "-u", str(ROOT / "src" / "pipeline.py"), script_path],
                cwd=str(ROOT),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            for line in proc.stdout:
                job["log"].append(line.rstrip())
            proc.wait()
            job["returncode"] = proc.returncode
        except Exception as e:
            job["log"].append(f"ERROR: {e}")
            job["returncode"] = -1
        finally:
            job["running"] = False

    threading.Thread(target=worker, daemon=True).start()
    return {"ok": True}


# --------------------------------------------------------------------------
# http
# --------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the console clean
        pass

    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj).encode("utf-8"), "application/json; charset=utf-8")

    def _find_script(self, vid: str) -> Path | None:
        direct = QUEUE_DIR / f"{vid}.json"
        if direct.exists():
            return direct
        for p in QUEUE_DIR.glob("*.json"):
            try:
                if load_script(p).video_id == vid:
                    return p
            except Exception:
                continue
        return None

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path
        qs = parse_qs(parsed.query)

        if route in ("/", "/index.html"):
            return self._send(200, (UI_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")

        if route == "/api/scripts":
            return self._json({"scripts": list_scripts()})

        if route == "/api/script":
            path = self._find_script(qs.get("id", [""])[0])
            if not path:
                return self._json({"error": "script nahi mila"}, 404)
            return self._json(script_detail(path))

        if route == "/api/render_status":
            job = RENDER_JOBS.get(qs.get("id", [""])[0])
            if not job:
                return self._json({"running": False, "log": [], "returncode": None})
            return self._json(job)

        if route == "/api/image":
            p = _image_path(qs.get("id", [""])[0], qs.get("kind", [""])[0], qs.get("key", [""])[0])
            if not p.exists():
                return self._json({"error": "not found"}, 404)
            return self._send(200, p.read_bytes(), "image/png")

        if route == "/api/motion":
            clip = find_motion(qs.get("id", [""])[0], qs.get("key", [""])[0])
            if not clip:
                return self._json({"error": "not found"}, 404)
            return self._send(200, clip.read_bytes(), "video/mp4")

        if route == "/api/video":
            vid = qs.get('id', [''])[0]
            p = OUTPUT_DIR / vid / f'{vid}.mp4'
            if not p.exists():
                return self._json({"error": "not found"}, 404)
            return self._send(200, p.read_bytes(), "video/mp4")

        return self._json({"error": "unknown route"}, 404)

    def do_POST(self):
        route = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")

        if route == "/api/upload":
            try:
                return self._json(save_image(
                    payload["video_id"], payload["kind"], payload["key"], payload["data"]
                ))
            except Exception as e:
                return self._json({"ok": False, "error": str(e)}, 400)

        if route == "/api/delete_image":
            return self._json(delete_image(payload["video_id"], payload["kind"], payload["key"]))

        if route == "/api/new_script":
            return self._json(create_script(payload))

        if route == "/api/reel_transcript":
            from reel_transcribe import transcribe_reel
            try:
                raw = None
                if payload.get("data"):
                    raw = base64.b64decode(payload["data"].partition(",")[2] or payload["data"])
                result = transcribe_reel(url=payload.get("url", ""), file_bytes=raw,
                                         filename=payload.get("filename", ""),
                                         language=payload.get("language") or None)
                return self._json({"ok": True, **result})
            except Exception as e:
                return self._json({"ok": False, "error": str(e)})

        if route == "/api/set_mode":
            return self._json(set_mode(payload["video_id"], payload["mode"]))

        if route == "/api/render":
            return self._json(start_render(payload["video_id"], payload["script_path"]))

        return self._json({"error": "unknown route"}, 404)


def main():
    for d in (QUEUE_DIR, CACHE_DIR, OUTPUT_DIR):
        d.mkdir(exist_ok=True)
    # The studio answers to whoever can reach it - it has no password,
    # it reads and writes files, and it can spend API credits. On
    # localhost that is only this machine. Opening it to the network is
    # what lets a phone or another computer use it, so it is offered,
    # but never without being asked for.
    lan = "--lan" in sys.argv or os.environ.get("YNK_LAN") == "1"
    host = "0.0.0.0" if lan else "127.0.0.1"
    server = ThreadingHTTPServer((host, PORT), Handler)
    url = f"http://localhost:{PORT}"
    if lan:
        import socket
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            probe.connect(("8.8.8.8", 80))
            mine = probe.getsockname()[0]
        except Exception:
            mine = socket.gethostbyname(socket.gethostname())
        finally:
            probe.close()
        print(f"Network pe khula hai: http://{mine}:{PORT}")
        print("Isi WiFi par koi bhi ise khol sakta hai - koi password nahi hai.")
    print(f"Control panel chal raha hai: {url}")
    print("Band karne ke liye Ctrl+C")
    threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nBand kar diya.")


if __name__ == "__main__":
    main()
