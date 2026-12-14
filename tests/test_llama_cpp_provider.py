"""Tests for the verified loopback llama.cpp server provider.

The GGUF fixture is synthetic bytes. The loopback HTTP server is a protocol
stub, not llama.cpp and not evidence of real model inference.
"""
from __future__ import annotations

from dataclasses import replace
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import threading
from typing import Any

import pytest

from body_of_secrets.brain.llama_cpp_provider import VerifiedLlamaCppServerProvider


def _write_artifact(tmp_path: Path, *, status: str = "verified") -> tuple[Path, Path, str]:
    model = tmp_path / "fixture-Q4_K_M.gguf"
    model.write_bytes(b"synthetic test bytes; not a model")
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    manifest = tmp_path / "model.manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "1.0",
                "id": "test/fixture-model",
                "name": "Synthetic GGUF fixture",
                "version": "test-1",
                "publisher": "5-Senses tests",
                "license": {"spdx": "MIT"},
                "source": {"notes": "Synthetic test artifact only"},
                "artifacts": [
                    {
                        "id": "fixture-q4km",
                        "role": "quantized",
                        "format": "gguf",
                        "filename": model.name,
                        "size_bytes": model.stat().st_size,
                        "sha256": digest,
                        "quantization": {"method": "Q4_K_M"},
                        "supported_backends": ["llama.cpp"],
                        "validation": {"status": status},
                    }
                ],
            },
            separators=(",", ":"),
        ),
        encoding="utf-8",
    )
    return manifest, model, digest


@pytest.fixture
def local_server():
    requests: list[tuple[str, dict[str, Any] | None, dict[str, str]]] = []

    class Handler(BaseHTTPRequestHandler):
        advertised_model_id = "fixture-served-model"

        def log_message(self, _format: str, *_args: Any) -> None:
            return

        def _send(self, status: int, payload: dict[str, Any]) -> None:
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self) -> None:
            requests.append(("GET " + self.path, None, dict(self.headers)))
            self._send(200, {"data": [{"id": self.advertised_model_id}]})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length))
            requests.append(("POST " + self.path, payload, dict(self.headers)))
            self._send(
                200,
                {
                    "model": self.advertised_model_id,
                    "choices": [{"message": {"content": "local fixture response"}}],
                },
            )

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield (
            f"http://127.0.0.1:{server.server_port}/v1",
            requests,
            Handler,
        )
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def _provider(
    manifest: Path,
    model: Path,
    digest: str,
    base_url: str,
) -> VerifiedLlamaCppServerProvider:
    return VerifiedLlamaCppServerProvider(
        manifest_path=manifest,
        model_path=model,
        artifact_id="fixture-q4km",
        trusted_sha256=digest,
        served_model_id="fixture-served-model",
        base_url=base_url,
    )


def test_provider_verifies_artifact_and_uses_only_loopback(local_server, tmp_path):
    base_url, requests, _handler = local_server
    manifest, model, digest = _write_artifact(tmp_path)
    provider = _provider(manifest, model, digest, base_url)

    assert provider.complete("system", "question") == "local fixture response"
    assert [request[0] for request in requests] == [
        "GET /v1/models",
        "POST /v1/chat/completions",
    ]
    payload = requests[1][1]
    assert payload is not None
    assert payload["model"] == "fixture-served-model"
    assert payload["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "question"},
    ]
    assert "Authorization" not in requests[1][2]
    assert provider.artifact_provenance["artifact_sha256"] == digest
    assert provider.artifact_provenance["runtime_loaded_bytes_attested"] is False


def test_provider_rejects_non_loopback_endpoint(tmp_path):
    manifest, model, digest = _write_artifact(tmp_path)
    with pytest.raises(ValueError, match="loopback"):
        _provider(manifest, model, digest, "http://example.com:8080/v1")


def test_provider_rejects_unverified_manifest_artifact(tmp_path, local_server):
    base_url, _requests, _handler = local_server
    manifest, model, digest = _write_artifact(tmp_path, status="unverified")
    with pytest.raises(ValueError, match="marked verified"):
        _provider(manifest, model, digest, base_url)


def test_provider_requires_independent_digest_pin_to_match_manifest(tmp_path, local_server):
    base_url, _requests, _handler = local_server
    manifest, model, _digest = _write_artifact(tmp_path)
    with pytest.raises(ValueError, match="independently supplied"):
        _provider(manifest, model, "f" * 64, base_url)


def test_provider_rejects_artifact_hash_mismatch(tmp_path, local_server):
    base_url, _requests, _handler = local_server
    manifest, model, digest = _write_artifact(tmp_path)
    original = model.read_bytes()
    model.write_bytes(b"X" + original[1:])
    with pytest.raises(RuntimeError, match="SHA-256 mismatch"):
        _provider(manifest, model, digest, base_url)


def test_provider_rejects_artifact_change_after_initial_verification(
    tmp_path, local_server
):
    base_url, requests, _handler = local_server
    manifest, model, digest = _write_artifact(tmp_path)
    provider = _provider(manifest, model, digest, base_url)
    model.write_bytes(b"changed after provider initialization")

    with pytest.raises(RuntimeError, match="changed after verification"):
        provider.complete("system", "question")
    assert requests == []


def test_provider_requires_endpoint_to_advertise_configured_model(
    tmp_path, local_server
):
    base_url, requests, handler = local_server
    manifest, model, digest = _write_artifact(tmp_path)
    handler.advertised_model_id = "different-model"
    provider = _provider(manifest, model, digest, base_url)

    with pytest.raises(RuntimeError, match="not advertised"):
        provider.complete("system", "question")
    assert len(requests) == 1
    assert requests[0][0] == "GET /v1/models"


def test_provider_rejects_duplicate_manifest_keys(tmp_path, local_server):
    base_url, _requests, _handler = local_server
    manifest, model, digest = _write_artifact(tmp_path)
    manifest.write_text(
        '{"manifest_version":"1.0","manifest_version":"1.0"}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate JSON key"):
        _provider(manifest, model, digest, base_url)


def test_default_provider_requires_explicit_verified_local_configuration(
    monkeypatch, tmp_path
):
    from body_of_secrets.brain import providers

    manifest, model, digest = _write_artifact(tmp_path)
    monkeypatch.setattr(
        providers,
        "SETTINGS",
        replace(
            providers.SETTINGS,
            preferred_provider="llama_cpp_server",
            llama_cpp_manifest=str(manifest),
            llama_cpp_model_path=str(model),
            llama_cpp_artifact_id="fixture-q4km",
            llama_cpp_trusted_sha256=digest,
            llama_cpp_served_model_id="fixture-served-model",
        ),
    )
    provider = providers.default_provider()
    assert isinstance(provider, VerifiedLlamaCppServerProvider)
    assert provider.artifact_provenance["artifact_verification"] == (
        "local_sha256_matches_independent_pin"
    )
