"""Explicit local FLUX inference. No model downloads or remote fallback."""
from __future__ import annotations
import os
from pathlib import Path
from typing import Any

MAX_IMAGE_PIXELS = 4_194_304
_UNSAFE_WEIGHT_SUFFIXES = {".bin", ".pt", ".pth", ".ckpt", ".pkl", ".pickle"}

def validate_dimensions(width: int, height: int) -> None:
    if isinstance(width, bool) or isinstance(height, bool):
        raise ValueError("Image dimensions must be integers.")
    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError("Image dimensions must be integers.")
    if width < 256 or height < 256:
        raise ValueError("Image dimensions must be at least 256 × 256.")
    if width % 16 or height % 16:
        raise ValueError("FLUX image dimensions must be multiples of 16.")
    if width * height > MAX_IMAGE_PIXELS:
        raise ValueError(f"Image exceeds the {MAX_IMAGE_PIXELS:,}-pixel safety limit.")

def build_aircraft_prompt(aircraft: str, environment: str, *, lighting: str = "natural cinematic light", camera: str = "85mm aviation photography lens", details: str = "") -> str:
    """Build a grounded photo prompt from caller-supplied scene choices."""
    for label, value in (("aircraft", aircraft), ("environment", environment), ("lighting", lighting), ("camera", camera)):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{label} must be a non-empty string.")
        if len(value) > 500:
            raise ValueError(f"{label} is too long.")
    if not isinstance(details, str) or len(details) > 1000:
        raise ValueError("details must be a string of at most 1000 characters.")
    optional_details = f", {details.strip()}" if details.strip() else ""
    return (
        f"Photorealistic {aircraft}, flying through {environment}; accurate aircraft geometry and proportions, "
        "physically plausible metallic fuselage reflections, visible panel lines and rivets, realistic materials, "
        f"atmospheric scattering, {lighting}, volumetric light where physically appropriate, {camera}, "
        f"documentary aviation photography, fine photographic grain{optional_details}. "
        "No illustration, no cartoon, no text, no watermark."
    )

def _local_directory(value: str | os.PathLike[str], label: str) -> Path:
    path = Path(value).expanduser()
    if path.is_symlink():
        raise ValueError(f"{label} must not be a symlink: {path}")
    path = path.resolve(strict=True)
    if not path.is_dir():
        raise ValueError(f"{label} must be an existing local directory: {path}")
    for item in path.rglob("*"):
        if item.is_symlink():
            raise ValueError(f"{label} contains a symlink: {item}")
        if item.is_file() and item.suffix.lower() in _UNSAFE_WEIGHT_SUFFIXES:
            raise ValueError(f"{label} contains a pickle-capable weight file: {item}")
    if not list(path.rglob("*.safetensors")):
        raise ValueError(f"{label} must contain at least one safetensors weight file.")
    return path

def select_device(torch_module: Any) -> tuple[str, Any]:
    if torch_module.cuda.is_available():
        dtype = torch_module.bfloat16 if torch_module.cuda.is_bf16_supported() else torch_module.float16
        return "cuda", dtype
    backends = getattr(torch_module, "backends", None)
    mps = getattr(backends, "mps", None) if backends is not None else None
    if mps is not None and mps.is_available():
        return "mps", torch_module.float16
    return "cpu", torch_module.float32

def load_flux_pipeline(model_dir: str | os.PathLike[str], lora_dir: str | os.PathLike[str]) -> tuple[Any, str, str]:
    """Load caller-provisioned local safetensors directories only."""
    try:
        import torch
        from diffusers import DiffusionPipeline
    except ImportError as exc:
        raise ImportError("Install optional visual dependencies with pip install 'body-of-secrets[visual]'.") from exc
    model_path = _local_directory(model_dir, "FLUX model")
    lora_path = _local_directory(lora_dir, "Aircraft LoRA")
    lora_weights = list(lora_path.rglob("*.safetensors"))
    if len(lora_weights) != 1:
        raise ValueError("Aircraft LoRA directory must contain exactly one safetensors file.")
    weight_name = lora_weights[0].relative_to(lora_path).as_posix()
    device, dtype = select_device(torch)
    pipeline = DiffusionPipeline.from_pretrained(
        str(model_path), torch_dtype=dtype, local_files_only=True, use_safetensors=True
    )
    pipeline.load_lora_weights(
        str(lora_path), weight_name=weight_name, local_files_only=True, use_safetensors=True
    )
    pipeline.to(device)
    return pipeline, device, str(dtype)

def generate_image(pipeline: Any, prompt: str, output_path: str | os.PathLike[str], *, width: int = 1024, height: int = 1024, steps: int = 4, seed: int = 0, device: str = "cpu") -> Path:
    import torch
    validate_dimensions(width, height)
    if not isinstance(prompt, str) or not prompt.strip():
        raise ValueError("prompt must be a non-empty string.")
    if not 1 <= steps <= 20:
        raise ValueError("FLUX schnell steps must be in [1, 20].")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer.")
    output = Path(output_path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    generator = torch.Generator(device=device).manual_seed(seed)
    with torch.inference_mode():
        result = pipeline(prompt, width=width, height=height, num_inference_steps=steps, guidance_scale=0.0, generator=generator)
    if not getattr(result, "images", None):
        raise RuntimeError("FLUX pipeline returned no images.")
    image = result.images[0]
    if image.size != (width, height):
        raise RuntimeError(f"Pipeline returned {image.size}, expected {(width, height)}.")
    image.save(output, format="PNG")
    if not output.is_file() or output.stat().st_size == 0:
        raise IOError(f"Generated image was not written correctly: {output}")
    return output
