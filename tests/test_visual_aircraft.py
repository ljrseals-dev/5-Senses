"""Dependency-light tests for the optional aircraft visual subsystem."""
from __future__ import annotations

import numpy as np
import pytest

from body_of_secrets.visual.aircraft.generator import (
    _local_directory,
    build_aircraft_prompt,
    validate_dimensions,
)
from body_of_secrets.visual.aircraft.pipeline import run_aircraft_pipeline
from body_of_secrets.visual.aircraft.provenance import artifact_manifest
from body_of_secrets.visual.aircraft.sensor_effects import (
    LensProfile,
    apply_validated_lens_effects,
)


@pytest.mark.parametrize(
    "dimensions", [(1024, 1024), (1280, 720), (1920, 1088)]
)
def test_valid_dimensions(dimensions: tuple[int, int]) -> None:
    validate_dimensions(*dimensions)


@pytest.mark.parametrize(
    "dimensions",
    [(0, 1024), (255, 256), (1025, 1024), (4096, 2048), (True, 1024)],
)
def test_rejects_invalid_dimensions(dimensions: tuple[int, int]) -> None:
    with pytest.raises(ValueError):
        validate_dimensions(*dimensions)


def test_build_aircraft_prompt_includes_scene_and_camera() -> None:
    prompt = build_aircraft_prompt(
        "commercial airliner", "low Earth orbit",
        lighting="starlight", camera="85mm lens",
    )
    assert "commercial airliner" in prompt
    assert "low Earth orbit" in prompt
    assert "85mm lens" in prompt
    assert "No illustration" in prompt


def test_build_aircraft_prompt_rejects_empty_scene() -> None:
    with pytest.raises(ValueError):
        build_aircraft_prompt("", "deep space")


def test_artifact_manifest_hashes_files(tmp_path) -> None:
    artifact = tmp_path / "model"
    artifact.mkdir()
    (artifact / "weights.safetensors").write_bytes(b"test-weights")
    first = artifact_manifest(artifact)
    second = artifact_manifest(artifact)
    assert first["sha256"] == second["sha256"]
    assert first["files"] == 1
    assert first["kind"] == "directory"


def test_artifact_manifest_rejects_empty_directory(tmp_path) -> None:
    with pytest.raises(ValueError):
        artifact_manifest(tmp_path)


def test_model_directory_accepts_local_safetensors(tmp_path) -> None:
    (tmp_path / "model.safetensors").write_bytes(b"test-weights")
    assert _local_directory(tmp_path, "FLUX model") == tmp_path.resolve()


def test_model_directory_requires_safetensors(tmp_path) -> None:
    with pytest.raises(ValueError, match="safetensors"):
        _local_directory(tmp_path, "FLUX model")


def test_model_directory_rejects_pickle_capable_weights(tmp_path) -> None:
    (tmp_path / "model.bin").write_bytes(b"not-a-real-checkpoint")
    with pytest.raises(ValueError, match="pickle-capable"):
        _local_directory(tmp_path, "FLUX model")


def test_sensor_effect_requires_explicit_local_checkout(tmp_path) -> None:
    image = np.zeros((32, 32, 3), dtype=np.uint8)
    with pytest.raises(FileNotFoundError):
        apply_validated_lens_effects(image, tmp_path, profile=LensProfile())


def test_pipeline_refuses_requested_sensor_effect_without_library() -> None:
    with pytest.raises(ValueError, match="perturbation_root"):
        run_aircraft_pipeline(
            prompt="Photorealistic aircraft",
            model_dir="unused-model",
            lora_dir="unused-lora",
            output_path="unused.png",
            apply_lens=True,
        )
