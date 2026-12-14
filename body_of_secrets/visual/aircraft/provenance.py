"""Deterministic provenance helpers for local model artifacts."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
from typing import Any

def sha256_file(path: Path, *, chunk_size: int = 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()

def artifact_manifest(value: str | os.PathLike[str]) -> dict[str, Any]:
    """Hash a local file or directory without following symlinks."""
    path = Path(value).expanduser()
    if path.is_symlink():
        raise ValueError(f"Artifact path must not be a symlink: {path}")
    path = path.resolve(strict=True)
    if path.is_file():
        return {"path": str(path), "kind": "file", "sha256": sha256_file(path), "files": 1}
    if not path.is_dir():
        raise ValueError(f"Artifact must be a regular file or directory: {path}")
    entries: list[tuple[str, str]] = []
    for item in sorted(path.rglob("*")):
        if item.is_symlink():
            raise ValueError(f"Artifact directory contains a symlink: {item}")
        if item.is_file():
            entries.append((item.relative_to(path).as_posix(), sha256_file(item)))
    if not entries:
        raise ValueError(f"Artifact directory is empty: {path}")
    digest = hashlib.sha256()
    for relative, file_hash in entries:
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return {"path": str(path), "kind": "directory", "sha256": digest.hexdigest(), "files": len(entries)}
