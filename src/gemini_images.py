"""Character-consistent image generation via Gemini (Nano Banana).

The trick for consistency: generate one clean reference image per
character first, then pass that reference image back in as *input*
alongside the text prompt for every subsequent scene. The model looks
at the reference pixels and redraws the same character in the new
scene, instead of re-imagining them from text each time.
"""
from __future__ import annotations

import base64
import os
import time
from pathlib import Path

import requests

API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"
MODEL = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")

STYLE_GUIDE = (
    "Flat 2D cartoon illustration style, bold clean black outlines, "
    "flat colour fills with minimal cel-shading, simple geometric "
    "shapes, vibrant but slightly muted colour palette, YouTube Shorts "
    "story-illustration aesthetic. No text, no watermark, no logos in "
    "the image itself. Vertical 9:16 composition, subject centred with "
    "clear headroom for captions at the bottom third."
)


class GeminiImageError(RuntimeError):
    pass


def _api_key() -> str:
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise GeminiImageError(
            "GEMINI_API_KEY .env me nahi mila. .env file check karein "
            "(cp .env.example .env karke key daalein)."
        )
    return key


def _call(parts: list[dict], retries: int = 3) -> bytes:
    url = f"{API_BASE}/{MODEL}:generateContent"
    headers = {"x-goog-api-key": _api_key(), "Content-Type": "application/json"}
    payload = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {"responseModalities": ["IMAGE"]},
    }
    last_err = None
    for attempt in range(retries):
        resp = requests.post(url, headers=headers, json=payload, timeout=60)
        if resp.status_code == 429:
            wait = 5 * (attempt + 1)
            time.sleep(wait)
            last_err = f"429 rate-limited, retried after {wait}s"
            continue
        if resp.status_code != 200:
            raise GeminiImageError(f"Gemini API error {resp.status_code}: {resp.text[:500]}")
        data = resp.json()
        try:
            cands = data["candidates"][0]["content"]["parts"]
        except (KeyError, IndexError):
            raise GeminiImageError(f"Unexpected response shape: {data}")
        for p in cands:
            inline = p.get("inlineData") or p.get("inline_data")
            if inline and inline.get("data"):
                return base64.b64decode(inline["data"])
        raise GeminiImageError(f"Response me koi image part nahi mila: {data}")
    raise GeminiImageError(last_err or "Gemini image call failed after retries")


def generate_character_reference(description: str, style: str, out_path: Path) -> Path:
    """One-time full-body reference sheet for a character, used as the
    visual anchor for every scene they appear in."""
    prompt = (
        f"{style}\n\n"
        f"Character reference sheet, single character, full body, "
        f"neutral standing pose, plain light-grey background, front-facing, "
        f"clearly visible face and outfit so this exact design can be "
        f"reused consistently in later illustrations.\n\n"
        f"Character: {description}"
    )
    img_bytes = _call([{"text": prompt}])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(img_bytes)
    return out_path


def generate_scene(
    scene_description: str,
    style: str,
    out_path: Path,
    character_refs: list[Path] | None = None,
) -> Path:
    """Generate one story scene, anchored to character reference images
    so the same people/faces/outfits stay consistent across the video."""
    parts: list[dict] = []
    ref_note = ""
    if character_refs:
        for ref in character_refs:
            b64 = base64.b64encode(ref.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/png", "data": b64}})
        ref_note = (
            "Use the attached reference image(s) as the exact visual design "
            "for the matching character(s) in this scene - same face, same "
            "outfit, same colours. Keep the character's identity 100% "
            "consistent with the reference; only the pose, expression and "
            "setting should change to match the new scene.\n\n"
        )
    prompt = f"{style}\n\n{ref_note}Scene: {scene_description}"
    parts.insert(0, {"text": prompt})
    img_bytes = _call(parts)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(img_bytes)
    return out_path
