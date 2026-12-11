"""Tests for the optional offline C++ provider's safe configuration boundary."""

from __future__ import annotations

from pathlib import Path

import pytest

from body_of_secrets.brain.providers.offline_cpp import OfflineCppProvider


def _files(tmp_path: Path) -> tuple[Path, Path]:
    library = tmp_path / "libollm.so"
    model = tmp_path / "model.ollm"
    library.write_bytes(b"not a real shared library")
    model.write_bytes(b"not a real model")
    return library, model


def test_provider_validates_absolute_paths(tmp_path: Path) -> None:
    library, model = _files(tmp_path)
    with pytest.raises(ValueError, match="absolute"):
        OfflineCppProvider("relative.so", model)
    with pytest.raises(ValueError, match="absolute"):
        OfflineCppProvider(library, "relative.ollm")


def test_provider_rejects_symlink_artifacts(tmp_path: Path) -> None:
    library, model = _files(tmp_path)
    linked = tmp_path / "linked-model.ollm"
    linked.symlink_to(model)
    with pytest.raises(RuntimeError, match="non-symlink"):
        OfflineCppProvider(library, linked)


@pytest.mark.parametrize("kwargs", [
    {"max_tokens": 0},
    {"max_tokens": 4097},
    {"context_limit": 0},
    {"threads": 0},
    {"threads": 257},
    {"max_model_bytes": 0},
    {"max_context_bytes": 0},
])
def test_provider_rejects_unsafe_limits(tmp_path: Path, kwargs: dict[str, int]) -> None:
    library, model = _files(tmp_path)
    with pytest.raises(ValueError):
        OfflineCppProvider(library, model, **kwargs)


def test_provider_does_not_load_native_library_until_completion(tmp_path: Path) -> None:
    library, model = _files(tmp_path)
    provider = OfflineCppProvider(library, model)
    assert provider._lib is None
    assert provider._model is None
    provider.close()
    provider.close()


def test_provider_rejects_missing_model(tmp_path: Path) -> None:
    library = tmp_path / "libollm.so"
    library.write_bytes(b"placeholder")
    with pytest.raises(RuntimeError, match="Model"):
        OfflineCppProvider(library, tmp_path / "missing.ollm")
