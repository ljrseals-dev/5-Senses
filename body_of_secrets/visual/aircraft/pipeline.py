"""End-to-end local aircraft image pipeline with explicit post-processing."""
from __future__ import annotations
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
import numpy as np
from .generator import generate_image, load_flux_pipeline
from .provenance import artifact_manifest
from .sensor_effects import LensProfile, UPSTREAM_INSPECTED_COMMIT, UPSTREAM_REPOSITORY, apply_validated_lens_effects, apply_validated_sensor_noise

@dataclass(frozen=True)
class AircraftPipelineResult:
    raw_image: str
    final_image: str
    metadata_file: str
    sensor_effects_applied: tuple[str, ...]
    device: str

def run_aircraft_pipeline(*, prompt: str, model_dir: str | os.PathLike[str], lora_dir: str | os.PathLike[str], output_path: str | os.PathLike[str], width: int = 1024, height: int = 1024, steps: int = 4, seed: int = 0, perturbation_root: str | os.PathLike[str] | None = None, apply_lens: bool = False, apply_sensor_noise: bool = False, lens_profile: LensProfile = LensProfile()) -> AircraftPipelineResult:
    """Generate locally, optionally perturb, and write a provenance sidecar."""
    if (apply_lens or apply_sensor_noise) and perturbation_root is None:
        raise ValueError("Sensor effects were requested but perturbation_root was not supplied.")
    try:
        import cv2
        from PIL import Image
    except ImportError as exc:
        raise ImportError("Install optional visual dependencies with pip install 'body-of-secrets[visual]'.") from exc

    output = Path(output_path).expanduser()
    output.parent.mkdir(parents=True, exist_ok=True)
    raw_path = output.with_name(output.stem + ".raw.png")
    pipeline, device, dtype = load_flux_pipeline(model_dir, lora_dir)
    try:
        generate_image(pipeline, prompt, raw_path, width=width, height=height, steps=steps, seed=seed, device=device)
    finally:
        del pipeline

    with Image.open(raw_path) as source:
        rgb = source.convert("RGB")
        image_bgr = cv2.cvtColor(np.asarray(rgb), cv2.COLOR_RGB2BGR)
    applied: list[str] = []
    if apply_lens:
        image_bgr = apply_validated_lens_effects(image_bgr, perturbation_root, profile=lens_profile)
        applied.append("ptlens_distortion_vignetting_chromatic_aberration")
    if apply_sensor_noise:
        image_bgr = apply_validated_sensor_noise(image_bgr, perturbation_root, seed=seed)
        applied.append("poisson_gaussian_sensor_noise")
    if not cv2.imwrite(str(output), image_bgr):
        raise IOError(f"Unable to write final image: {output}")

    metadata_path = output.with_suffix(output.suffix + ".metadata.json")
    metadata: dict[str, Any] = {
        "schema_version": 1, "prompt": prompt, "dimensions": {"width": width, "height": height},
        "seed": seed, "steps": steps, "guidance_scale": 0.0, "device": device, "dtype": dtype,
        "model": artifact_manifest(model_dir), "lora": artifact_manifest(lora_dir),
        "raw_image": str(raw_path.resolve()), "final_image": str(output.resolve()),
        "sensor_effects": {"requested": {"lens": apply_lens, "poisson_gaussian_noise": apply_sensor_noise}, "applied": applied},
    }
    if applied:
        metadata["sensor_library"] = {
            "repository": UPSTREAM_REPOSITORY,
            "inspected_commit": UPSTREAM_INSPECTED_COMMIT,
            "note": "The local checkout commit must be independently verified.",
        }
    metadata_path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return AircraftPipelineResult(str(raw_path), str(output), str(metadata_path), tuple(applied), device)
