"""Verified local GGUF artifact adapter for an operator-managed llama.cpp server.

This provider verifies a local artifact against an independently supplied SHA-256
pin and a local LLM-models manifest, then talks only to an explicitly selected
loopback OpenAI-compatible endpoint. It does not download, launch, or manage a
runtime process and cannot attest which bytes the server actually loaded.
"""
from __future__ import annotations

import hashlib
import http.client
import json
import math
import os
from pathlib import Path
import re
from typing import Any, Mapping
from urllib.parse import urlsplit


_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_MAX_RESPONSE_BYTES = 2 * 1024 * 1024
_HASH_CHUNK_BYTES = 1024 * 1024


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(_HASH_CHUNK_BYTES)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _regular_file(value: str | os.PathLike[str], label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError(f"{label} path must be absolute")
    if path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK):
        raise ValueError(f"{label} must be a readable, non-symlink regular file: {path}")
    return path.resolve(strict=True)


class VerifiedLlamaCppServerProvider:
    """LLMProvider adapter for a separately managed local llama.cpp server.

    The artifact's expected digest must be provisioned independently of the
    model download and manifest source. The manifest's verified label alone
    is not treated as a trust anchor.
    """

    def __init__(
        self,
        *,
        manifest_path: str | os.PathLike[str],
        model_path: str | os.PathLike[str],
        artifact_id: str,
        trusted_sha256: str,
        served_model_id: str,
        base_url: str = "http://127.0.0.1:8080/v1",
        max_tokens: int = 512,
        temperature: float = 0.2,
        timeout: float = 120.0,
    ) -> None:
        if not isinstance(trusted_sha256, str) or not _SHA256.fullmatch(trusted_sha256):
            raise ValueError("trusted_sha256 must be a lowercase 64-character SHA-256 pin")
        if not isinstance(artifact_id, str) or not artifact_id.strip():
            raise ValueError("artifact_id must be a non-empty string")
        if not isinstance(served_model_id, str) or not served_model_id.strip():
            raise ValueError("served_model_id must be a non-empty string")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int):
            raise ValueError("max_tokens must be an integer between 1 and 32768")
        if not 1 <= max_tokens <= 32768:
            raise ValueError("max_tokens must be between 1 and 32768")
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)):
            raise ValueError("temperature must be a finite number between 0 and 2")
        if not math.isfinite(float(temperature)) or not 0 <= float(temperature) <= 2:
            raise ValueError("temperature must be a finite number between 0 and 2")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
            raise ValueError("timeout must be a finite number in (0, 3600]")
        if not math.isfinite(float(timeout)) or not 0 < float(timeout) <= 3600:
            raise ValueError("timeout must be a finite number in (0, 3600]")

        self.manifest_path = _regular_file(manifest_path, "Model manifest")
        self.model_path = _regular_file(model_path, "Model artifact")
        self.artifact_id = artifact_id
        self.trusted_sha256 = trusted_sha256
        self.served_model_id = served_model_id
        self.max_tokens = max_tokens
        self.temperature = float(temperature)
        self.timeout = float(timeout)
        self._host, self._port, self._api_prefix = self._parse_loopback_url(base_url)

        manifest = self._read_manifest(self.manifest_path)
        self.model_id, self.model_version, artifact = self._select_artifact(
            manifest, artifact_id
        )
        self._verify_artifact(artifact)
        self.artifact_provenance = {
            "provider": "llama.cpp-openai-compatible",
            "backend": "llama.cpp",
            "model_id": self.model_id,
            "model_version": self.model_version,
            "artifact_id": artifact_id,
            "artifact_filename": artifact["filename"],
            "artifact_format": artifact["format"],
            "artifact_sha256": trusted_sha256,
            "artifact_size_bytes": self.model_path.stat().st_size,
            "quantization": (artifact.get("quantization") or {}).get("method"),
            "endpoint": base_url,
            "served_model_id": served_model_id,
            "artifact_verification": "local_sha256_matches_independent_pin",
            "runtime_loaded_bytes_attested": False,
        }
        self._file_fingerprint = self._fingerprint(self.model_path)

    @staticmethod
    def _parse_loopback_url(base_url: str) -> tuple[str, int, str]:
        if not isinstance(base_url, str):
            raise ValueError("base_url must be a loopback HTTP URL")
        parsed = urlsplit(base_url)
        if (
            parsed.scheme != "http"
            or parsed.hostname not in {"127.0.0.1", "::1"}
            or parsed.port is None
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "base_url must be a loopback URL using http://127.0.0.1:PORT "
                "or http://[::1]:PORT; "
                "remote hosts, credentials, query, and fragments are rejected"
            )
        prefix = parsed.path.rstrip("/")
        return parsed.hostname, parsed.port, prefix

    @staticmethod
    def _read_manifest(path: Path) -> dict[str, Any]:
        try:
            with path.open("r", encoding="utf-8") as handle:
                value = json.load(
                    handle,
                    object_pairs_hook=_unique_object,
                    parse_constant=_reject_constant,
                )
        except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
            raise ValueError(f"unable to read strict model manifest: {exc}") from exc
        if not isinstance(value, dict):
            raise ValueError("model manifest root must be an object")
        if value.get("manifest_version") != "1.0":
            raise ValueError("unsupported model manifest version")
        for key in ("id", "version", "publisher"):
            if not isinstance(value.get(key), str) or not value[key].strip():
                raise ValueError(f"model manifest {key} must be a non-empty string")
        license_info = value.get("license")
        if not isinstance(license_info, dict) or not any(
            isinstance(license_info.get(key), str) and license_info[key].strip()
            for key in ("spdx", "name")
        ):
            raise ValueError("model manifest must include license.spdx or license.name")
        if not isinstance(value.get("artifacts"), list) or not value["artifacts"]:
            raise ValueError("model manifest must include a non-empty artifacts array")
        return value

    @staticmethod
    def _select_artifact(
        manifest: Mapping[str, Any], artifact_id: str
    ) -> tuple[str, str, dict[str, Any]]:
        matches = [
            item for item in manifest["artifacts"]
            if isinstance(item, dict) and item.get("id") == artifact_id
        ]
        if len(matches) != 1:
            raise ValueError("artifact_id must identify exactly one manifest artifact")
        artifact = matches[0]
        if artifact.get("format") != "gguf":
            raise ValueError("llama.cpp provider requires a GGUF artifact")
        if not isinstance(artifact.get("filename"), str) or not artifact["filename"]:
            raise ValueError("manifest artifact filename is required")
        validation = artifact.get("validation")
        if not isinstance(validation, dict) or validation.get("status") != "verified":
            raise ValueError("manifest artifact must be locally marked verified")
        backends = artifact.get("supported_backends")
        if not isinstance(backends, list) or "llama.cpp" not in backends:
            raise ValueError("manifest artifact does not declare llama.cpp compatibility")
        manifest_digest = artifact.get("sha256")
        if not isinstance(manifest_digest, str) or not _SHA256.fullmatch(manifest_digest):
            raise ValueError("manifest artifact sha256 must be lowercase hexadecimal")
        return manifest["id"], manifest["version"], artifact

    def _verify_artifact(self, artifact: Mapping[str, Any]) -> None:
        if self.model_path.name != artifact["filename"]:
            raise ValueError("model_path filename does not match the manifest artifact")
        if artifact["sha256"] != self.trusted_sha256:
            raise ValueError(
                "manifest digest does not match the independently supplied trusted_sha256 pin"
            )
        actual_size = self.model_path.stat().st_size
        expected_size = artifact.get("size_bytes")
        if expected_size is not None:
            if isinstance(expected_size, bool) or not isinstance(expected_size, int):
                raise ValueError("manifest size_bytes must be an integer")
            if expected_size != actual_size:
                raise ValueError("model artifact size does not match the manifest")
        actual_digest = _sha256_file(self.model_path)
        if actual_digest != self.trusted_sha256:
            raise RuntimeError("model artifact SHA-256 mismatch; refusing local inference")

    @staticmethod
    def _fingerprint(path: Path) -> tuple[int, int, int, int]:
        info = path.stat()
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns

    def _assert_artifact_unchanged(self) -> None:
        if self.model_path.is_symlink() or not self.model_path.is_file():
            raise RuntimeError("model artifact path changed after verification")
        current = self._fingerprint(self.model_path)
        if current != self._file_fingerprint:
            if _sha256_file(self.model_path) != self.trusted_sha256:
                raise RuntimeError("model artifact changed after verification")
            self._file_fingerprint = current

    def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        connection = http.client.HTTPConnection(
            self._host, self._port, timeout=self.timeout
        )
        body = None if payload is None else json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
        headers = {"Accept": "application/json", "Connection": "close"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        try:
            connection.request(method, self._api_prefix + path, body=body, headers=headers)
            response = connection.getresponse()
            raw = response.read(_MAX_RESPONSE_BYTES + 1)
        except (OSError, TimeoutError, http.client.HTTPException) as exc:
            raise RuntimeError(f"local llama.cpp endpoint request failed: {exc}") from exc
        finally:
            connection.close()
        if len(raw) > _MAX_RESPONSE_BYTES:
            raise RuntimeError("local llama.cpp endpoint response exceeds the size limit")
        if response.status < 200 or response.status >= 300:
            detail = raw.decode("utf-8", "replace")[:500]
            raise RuntimeError(
                f"local llama.cpp endpoint returned HTTP {response.status}: {detail}"
            )
        try:
            value = json.loads(raw.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError) as exc:
            raise RuntimeError("local llama.cpp endpoint returned invalid JSON") from exc
        if not isinstance(value, dict):
            raise RuntimeError("local llama.cpp endpoint response must be a JSON object")
        return value

    def _verify_served_model(self) -> None:
        result = self._request("GET", "/models")
        models = result.get("data")
        if not isinstance(models, list):
            raise RuntimeError("local endpoint /models response lacks a data array")
        identifiers = {
            item.get("id") for item in models
            if isinstance(item, dict) and isinstance(item.get("id"), str)
        }
        if self.served_model_id not in identifiers:
            raise RuntimeError(
                "configured served_model_id was not advertised by the local endpoint"
            )

    def complete(self, system: str, user: str) -> str:
        if not isinstance(system, str) or not isinstance(user, str):
            raise TypeError("system and user prompts must be strings")
        self._assert_artifact_unchanged()
        self._verify_served_model()
        result = self._request(
            "POST",
            "/chat/completions",
            {
                "model": self.served_model_id,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "max_tokens": self.max_tokens,
                "temperature": self.temperature,
            },
        )
        response_model = result.get("model")
        if response_model is not None and response_model != self.served_model_id:
            raise RuntimeError("local endpoint responded with an unexpected model identifier")
        choices = result.get("choices")
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise RuntimeError("local llama.cpp response contains no completion choice")
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise RuntimeError("local llama.cpp response must contain non-empty text")
        return content
