"""Local, offline image generation - a drop-in replacement for
`gemini_images` that runs SDXL on the machine's own GPU.

Character consistency comes from IP-Adapter: the character's reference
sheet is fed in as an image prompt, so the model paints the same face
and outfit into each new scene instead of re-inventing them from text.

Built for a 6GB laptop GPU, so the pipeline is kept in fp16 and layers
are streamed to the GPU on demand rather than all resident at once.
"""
from __future__ import annotations

import gc
from pathlib import Path

ROOT = Path(__file__).parent.parent
CHECKPOINT = ROOT / "tools" / "ComfyUI" / "models" / "checkpoints" / "sd_xl_base_1.0.safetensors"
VAE_PATH = ROOT / "tools" / "ComfyUI" / "models" / "vae" / "sdxl_vae_fp16_fix.safetensors"
IPADAPTER_DIR = ROOT / "tools" / "ComfyUI" / "models" / "ipadapter"

# 9:16 at a resolution SDXL was actually trained near - going much
# higher on 6GB trades a lot of time for very little detail.
WIDTH, HEIGHT = 768, 1344

STYLE_GUIDE = (
    "flat 2d cartoon illustration, bold clean black outlines, flat colour "
    "fills, minimal cel shading, simple geometric shapes, vibrant slightly "
    "muted palette, indian setting, storybook illustration, vector art style, "
    "clean composition, centred subject"
)

NEGATIVE = (
    "photorealistic, 3d render, photograph, realistic skin, text, watermark, "
    "signature, letters, caption, subtitles, logo, extra fingers, deformed "
    "hands, mutated hands, bad anatomy, extra limbs, blurry, low quality, "
    "jpeg artifacts, grainy, cluttered, busy background, nsfw"
)

_PIPE = None


class LocalImageError(RuntimeError):
    pass


def _load_pipeline():
    """Loaded once and kept warm - the first call pays ~60s of disk IO,
    every later call reuses the resident pipeline."""
    global _PIPE
    if _PIPE is not None:
        return _PIPE

    try:
        import torch
        from diffusers import AutoencoderKL, StableDiffusionXLPipeline
    except ImportError as e:
        raise LocalImageError(
            f"Local stack install nahi hai ({e}). "
            "tools/ComfyUI/.venv me diffusers/torch install karein."
        ) from e

    if not CHECKPOINT.exists():
        raise LocalImageError(f"Checkpoint nahi mila: {CHECKPOINT}")
    if not torch.cuda.is_available():
        raise LocalImageError("CUDA available nahi hai - GPU driver check karein.")

    kwargs = {"torch_dtype": torch.float16, "use_safetensors": True}
    # The fp16-fix VAE avoids washed-out colours, but it is optional -
    # a half-downloaded or missing file should fall back to the VAE
    # baked into the checkpoint rather than abort the whole run.
    if VAE_PATH.exists():
        try:
            kwargs["vae"] = AutoencoderKL.from_single_file(
                str(VAE_PATH), torch_dtype=torch.float16
            )
        except Exception as e:
            print(f"  (VAE load nahi hua, checkpoint ka built-in VAE use ho raha hai: {e})")

    pipe = StableDiffusionXLPipeline.from_single_file(str(CHECKPOINT), **kwargs)

    # IP-Adapter is what keeps a character looking like themselves across
    # scenes. The weights live next to the checkpoint rather than in the
    # HF cache, because the hub downloader kept stalling on this repo.
    pipe.load_ip_adapter(
        str(IPADAPTER_DIR),
        subfolder="sdxl_models",
        weight_name="ip-adapter_sdxl_vit-h.safetensors",
        # A path containing "/" is treated as relative to IPADAPTER_DIR
        # itself, not to `subfolder`.
        image_encoder_folder="models/image_encoder",
    )

    # 6GB can't hold the whole pipeline, so move modules in as needed.
    pipe.enable_model_cpu_offload()
    # Slicing/tiling live on the VAE itself in diffusers >= 0.35.
    for method in ("enable_slicing", "enable_tiling"):
        fn = getattr(pipe.vae, method, None)
        if fn:
            fn()
    pipe.set_progress_bar_config(disable=True)

    _PIPE = pipe
    return pipe


def _generate(prompt: str, out_path: Path, refs: list[Path], ip_scale: float, seed: int | None):
    import torch
    from PIL import Image

    pipe = _load_pipeline()
    pipe.set_ip_adapter_scale(ip_scale if refs else 0.0)

    if refs:
        ip_images = [Image.open(r).convert("RGB").resize((512, 512)) for r in refs]
    else:
        # Once IP-Adapter is loaded the UNet always expects image embeds,
        # so a text-only generation still has to hand it something - a
        # blank frame at scale 0 contributes nothing to the result.
        ip_images = [Image.new("RGB", (512, 512), (128, 128, 128))]
    generator = torch.Generator("cuda").manual_seed(seed) if seed is not None else None

    result = pipe(
        prompt=prompt,
        negative_prompt=NEGATIVE,
        ip_adapter_image=ip_images,
        width=WIDTH,
        height=HEIGHT,
        num_inference_steps=28,
        guidance_scale=6.5,
        generator=generator,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    result.images[0].save(out_path)
    gc.collect()
    return out_path


def generate_character_reference(description: str, style: str, out_path: Path) -> Path:
    prompt = (
        f"{STYLE_GUIDE}, full body character reference, single character, "
        f"neutral standing pose, plain light grey background, front facing, "
        f"clearly visible face and outfit. {description}"
    )
    # A fixed seed per character makes re-runs reproducible.
    seed = abs(hash(description)) % (2**31)
    return _generate(prompt, out_path, refs=[], ip_scale=0.0, seed=seed)


def generate_scene(
    scene_description: str,
    style: str,
    out_path: Path,
    character_refs: list[Path] | None = None,
) -> Path:
    prompt = f"{STYLE_GUIDE}, {scene_description}"
    refs = [r for r in (character_refs or []) if r.exists()]
    # Enough IP-Adapter weight to hold the character, not so much that
    # every scene collapses back into the reference pose.
    return _generate(prompt, out_path, refs=refs, ip_scale=0.65, seed=None)
