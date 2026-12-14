"""Adapter for validated methods in sim-to-real-sensor-perturbation."""
from __future__ import annotations
import importlib.util
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any
import numpy as np

UPSTREAM_REPOSITORY = "https://github.com/adampjan/sim-to-real-sensor-perturbation"
UPSTREAM_INSPECTED_COMMIT = "285f42f025e6e25a5c8980d5e3ff46afce67bee6"
_NUMPY_RNG_LOCK = threading.Lock()

@dataclass(frozen=True)
class LensProfile:
    """Documented PTLens parameters; map resolution is deliberately modest."""
    lens_resolution: int = 256
    a: float = 0.015
    b: float = -0.08
    c: float = 0.067
    vk1: float = -0.5
    vignette_strength: float = 1.2
    br: float = -0.0001
    vr: float = 1.0003

def _load_upstream_module(root: str | os.PathLike[str], relative_file: str, module_name: str) -> ModuleType:
    base = Path(root).expanduser()
    if base.is_symlink():
        raise ValueError("Perturbation source root must not be a symlink.")
    base = base.resolve(strict=True)
    source = base / "perturbate" / relative_file
    if source.is_symlink() or not source.is_file():
        raise FileNotFoundError(f"Expected upstream source file was not found: {source}")
    spec = importlib.util.spec_from_file_location(module_name, source)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load upstream module: {source}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _validate_bgr(image_bgr: np.ndarray) -> None:
    if not isinstance(image_bgr, np.ndarray):
        raise TypeError("image_bgr must be a NumPy array.")
    if image_bgr.dtype != np.uint8 or image_bgr.ndim != 3 or image_bgr.shape[2] != 3:
        raise ValueError("image_bgr must be a uint8 H×W×3 BGR image.")

def apply_validated_lens_effects(image_bgr: np.ndarray, perturbation_root: str | os.PathLike[str], *, profile: LensProfile = LensProfile()) -> np.ndarray:
    """Apply PTLens distortion, vignetting, and chromatic aberration."""
    _validate_bgr(image_bgr)
    if not 64 <= profile.lens_resolution <= 512:
        raise ValueError("lens_resolution must be in [64, 512].")
    module = _load_upstream_module(perturbation_root, "lens_model.py", "_bos_upstream_lens_model")
    lens_type: Any = getattr(module, "LensModel")
    lens = lens_type(model="ptlens", lens_resolution=profile.lens_resolution, a=profile.a, b=profile.b, c=profile.c, vk1=profile.vk1, vignette_strength=profile.vignette_strength, br=profile.br, vr=profile.vr)
    lens.generateDistortionMap()
    lens.generateVignetteMap()
    lens.generateChomaticAberrationMap()
    output = lens.applyLens(image_bgr.copy())
    if not isinstance(output, np.ndarray) or output.shape != image_bgr.shape:
        raise RuntimeError("Upstream lens model returned an invalid image shape.")
    if output.dtype != np.uint8:
        raise RuntimeError("Upstream lens model returned an unexpected image dtype.")
    return output

def apply_validated_sensor_noise(image_bgr: np.ndarray, perturbation_root: str | os.PathLike[str], *, seed: int, pg_a: float = 0.01, pg_b: float = 0.004) -> np.ndarray:
    """Apply Poisson-Gaussian noise reproducibly and restore NumPy RNG state."""
    _validate_bgr(image_bgr)
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer.")
    if not 0 <= pg_a <= 1 or not 0 <= pg_b <= 1:
        raise ValueError("pg_a and pg_b must be in [0, 1].")
    module = _load_upstream_module(perturbation_root, "sensor_noise.py", "_bos_upstream_sensor_noise")
    noise_type: Any = getattr(module, "SensorNoise")
    noise = noise_type(model="poisson-gaussian", pg_a=pg_a, pg_b=pg_b)
    # The upstream API uses NumPy's process-global RNG; serialize our calls and
    # restore its state so this adapter does not leak its seed to other callers.
    with _NUMPY_RNG_LOCK:
        state = np.random.get_state()
        try:
            np.random.seed(seed)
            output = noise.applyNoise(image_bgr.copy())
        finally:
            np.random.set_state(state)
    if not isinstance(output, np.ndarray) or output.shape != image_bgr.shape:
        raise RuntimeError("Upstream sensor-noise model returned an invalid image shape.")
    if output.dtype != np.uint8:
        raise RuntimeError("Upstream sensor-noise model returned an unexpected image dtype.")
    return output
