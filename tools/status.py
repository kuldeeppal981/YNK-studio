"""Shows how far along a video is, stage by stage.

Every stage leaves its output on disk, so progress can be read from the
files themselves rather than from whatever log happens to be open. That
also means this works while a job is running, after it has crashed, and
days later.

    python tools/status.py            # every script in the queue
    python tools/status.py roopkund   # just this one
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
WIDTH = 24


def bar(done: int, total: int) -> str:
    if total <= 0:
        return "-" * WIDTH
    filled = round(WIDTH * done / total)
    return "#" * filled + "." * (WIDTH - filled)


def duration(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                          "format=duration", "-of", "default=nw=1:nk=1", str(p)],
                         capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def mmss(secs: float) -> str:
    return f"{int(secs // 60)}:{int(secs % 60):02d}"


def report(video_id: str) -> None:
    script_path = ROOT / "queue" / f"{video_id}.json"
    script = json.loads(script_path.read_text(encoding="utf-8"))
    beats = len(script["beats"])
    work = ROOT / "cache" / video_id

    voice = ROOT / "voiceover" / f"{video_id}.mp3"
    align = work / "alignment.json"
    music = ROOT / "assets" / "music" / f"{video_id}.mp3"
    sfx_done = (work / "sfx" / "bed_with_sfx.mp3").exists()
    stills = len(list((work / "stills").glob("beat_*.png")))
    clips = len(list((work / "scenes").glob("beat_*.mp4")))
    final = ROOT / "output" / video_id / f"{video_id}.mp4"

    print(f"{script['title']}")
    print(f"{beats} beats")
    print("")

    rows = [
        ("narration", 1 if voice.exists() else 0, 1,
         mmss(duration(voice)) if voice.exists() else ""),
        ("alignment", 1 if align.exists() else 0, 1, ""),
        ("ambience", 1 if music.exists() else 0, 1, ""),
        ("sound fx", 1 if sfx_done else 0, 1,
         "" if script.get("sfx") else "(script me nahi)"),
        ("stills", stills, beats, f"{stills}/{beats}"),
        ("motion clips", clips, beats, f"{clips}/{beats}"),
        ("final video", 1 if final.exists() else 0, 1,
         f"{mmss(duration(final))}  {final.stat().st_size // 1024 // 1024} MB"
         if final.exists() else ""),
    ]
    for name, done, total, note in rows:
        mark = "OK" if done >= total else "  "
        print(f"  {name:13} [{bar(done, total)}] {mark}  {note}")


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        ids = args
    else:
        ids = sorted(p.stem for p in (ROOT / "queue").glob("*.json"))
    for i, vid in enumerate(ids):
        if i:
            print("")
            print("-" * 52)
            print("")
        report(vid)


if __name__ == "__main__":
    main()
