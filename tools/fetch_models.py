"""Downloads the local image-generation models into ComfyUI's model tree.

Resumable: a partially downloaded file is continued via an HTTP Range
request rather than restarted, so a dropped connection doesn't cost the
whole 7GB again.
"""
from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path

COMFY = Path(__file__).parent / "ComfyUI"

HF = "https://huggingface.co"
DOWNLOADS = [
    (
        f"{HF}/stabilityai/stable-diffusion-xl-base-1.0/resolve/main/sd_xl_base_1.0.safetensors",
        "checkpoints/sd_xl_base_1.0.safetensors",
        "6.9 GB",
    ),
    (
        f"{HF}/madebyollin/sdxl-vae-fp16-fix/resolve/main/sdxl.vae.safetensors",
        "vae/sdxl_vae_fp16_fix.safetensors",
        "335 MB",
    ),
    (
        f"{HF}/h94/IP-Adapter/resolve/main/sdxl_models/ip-adapter_sdxl_vit-h.safetensors",
        "ipadapter/sdxl_models/ip-adapter_sdxl_vit-h.safetensors",
        "700 MB",
    ),
    (
        f"{HF}/h94/IP-Adapter/resolve/main/models/image_encoder/config.json",
        "ipadapter/models/image_encoder/config.json",
        "1 KB",
    ),
    (
        f"{HF}/h94/IP-Adapter/resolve/main/models/image_encoder/model.safetensors",
        "ipadapter/models/image_encoder/model.safetensors",
        "2.5 GB",
    ),
]


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def download(url: str, dest: Path, label: str) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    existing = dest.stat().st_size if dest.exists() else 0

    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    if existing:
        req.add_header("Range", f"bytes={existing}-")

    try:
        resp = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        if e.code == 416 and existing:  # already complete
            print(f"  {dest.name}: already complete ({human(existing)})", flush=True)
            return
        raise

    total = int(resp.headers.get("Content-Length", 0)) + existing
    mode = "ab" if existing and resp.status == 206 else "wb"
    if mode == "wb":
        existing = 0

    print(f"  {dest.name}: {label}, starting at {human(existing)}", flush=True)
    done = existing
    last_report = time.time()
    with dest.open(mode) as fh:
        while True:
            chunk = resp.read(1 << 20)
            if not chunk:
                break
            fh.write(chunk)
            done += len(chunk)
            if time.time() - last_report > 10:
                pct = f"{100*done/total:.0f}%" if total else "?"
                print(f"    {dest.name}: {human(done)} / {human(total)} ({pct})", flush=True)
                last_report = time.time()
    print(f"  {dest.name}: DONE {human(done)}", flush=True)


def main() -> int:
    print(f"Models ja rahe hain -> {COMFY / 'models'}", flush=True)
    failures = []
    for url, rel, label in DOWNLOADS:
        dest = COMFY / "models" / rel
        for attempt in range(3):
            try:
                download(url, dest, label)
                break
            except Exception as e:
                print(f"  {dest.name}: attempt {attempt+1} failed - {type(e).__name__}: {e}", flush=True)
                time.sleep(5)
        else:
            failures.append(rel)
    if failures:
        print("FAILED:", ", ".join(failures), flush=True)
        return 1
    print("SAB MODELS DOWNLOAD HO GAYE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
