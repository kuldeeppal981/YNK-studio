"""Turns a script JSON into a copy-paste manifest for manual image
generation on gemini.google.com (Pro subscription = free web usage),
when the API route is blocked by billing.

Usage:
    .venv/Scripts/python.exe src/export_prompts.py queue/thief_boss_01.json
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import gemini_images as gi
from schema import Script

ROOT = Path(__file__).parent.parent


def export(script_path: Path) -> Path:
    script = Script.from_dict(json.loads(script_path.read_text(encoding="utf-8")))
    work_dir = ROOT / "cache" / script.video_id
    char_dir = work_dir / "characters"
    scene_dir = work_dir / "scenes"

    lines = []
    lines.append(f"=== {script.video_id} — Manual Image Generation Manifest ===")
    lines.append("")
    lines.append("gemini.google.com kholo (apne Pro account se login).")
    lines.append("Har STEP ka prompt copy-paste karo, image generate karo,")
    lines.append("download karke bataye gaye exact path par save karo (filename")
    lines.append("bhi wahi rakhna, extension .png).")
    lines.append("")
    lines.append("-" * 70)
    lines.append("PART A — CHARACTER REFERENCES (pehle ye banao, ek-ek karke)")
    lines.append("-" * 70)

    for char in script.characters:
        save_path = char_dir / f"{char.id}.png"
        prompt = (
            f"{gi.STYLE_GUIDE}\n\n"
            f"Character reference sheet, single character, full body, "
            f"neutral standing pose, plain light-grey background, front-facing, "
            f"clearly visible face and outfit so this exact design can be "
            f"reused consistently in later illustrations.\n\n"
            f"Character: {char.description}"
        )
        lines.append(f"\n[STEP] Character: {char.name} ({char.id})")
        lines.append(f"SAVE TO: {save_path}")
        lines.append("PROMPT:")
        lines.append(prompt)
        lines.append("")

    lines.append("-" * 70)
    lines.append("PART B — SCENES (character refs ban jaane ke baad)")
    lines.append("Har scene ke prompt ke saath, us scene me jo characters")
    lines.append("hain unki PART A wali reference image bhi upload/attach")
    lines.append("karo (same chat me) taaki face/outfit consistent rahe.")
    lines.append("-" * 70)

    for i, beat in enumerate(script.beats):
        save_path = scene_dir / f"beat_{i:03d}.png"
        char_names = [c.name for c in script.characters if c.id in beat.characters]
        ref_note = (
            f"Attach reference image(s) for: {', '.join(char_names)}. "
            "Use the attached reference image(s) as the exact visual design "
            "for the matching character(s) - same face, same outfit, same "
            "colours. Keep identity 100% consistent with the reference; only "
            "pose/expression/setting changes.\n\n"
        ) if char_names else ""
        prompt = f"{gi.STYLE_GUIDE}\n\n{ref_note}Scene: {beat.scene}"
        lines.append(f"\n[STEP] Beat {i+1}/{len(script.beats)}" + (f" — {', '.join(char_names)}" if char_names else " — no characters"))
        lines.append(f"SAVE TO: {save_path}")
        lines.append("PROMPT:")
        lines.append(prompt)
        lines.append("")

    lines.append("-" * 70)
    lines.append("Sab images save hone ke baad ye chalao:")
    lines.append(f"  .venv/Scripts/python.exe src/pipeline.py {script_path}")
    lines.append("(pipeline already-saved images ko dekh ke unhi ko use karega,")
    lines.append("dobara generate nahi karega.)")

    out_path = work_dir / "manual_prompts.txt"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    char_dir.mkdir(parents=True, exist_ok=True)
    scene_dir.mkdir(parents=True, exist_ok=True)
    print(f"Manifest likh diya: {out_path}")
    print(f"Total {len(script.characters)} character(s) + {len(script.beats)} scene(s) = {len(script.characters)+len(script.beats)} images generate karni hain.")
    return out_path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python src/export_prompts.py queue/<script>.json")
        sys.exit(1)
    export(Path(sys.argv[1]))
