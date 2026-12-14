"""Provider-agnostic LLM interface (Muscle isolation).

The Brain never talks to a vendor SDK directly. Optional backends implement
LLMProvider.complete(system, user) -> str.
"""

from __future__ import annotations

import json
import os
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable

from body_of_secrets.config import SETTINGS


@runtime_checkable
class LLMProvider(Protocol):
    """Minimal interface any backend must satisfy."""

    def complete(self, system: str, user: str) -> str: ...


class CallableProvider:
    """Wrap any callable for testing or custom backends."""

    def __init__(self, fn: Callable[[str, str], str]):
        self._fn = fn

    def complete(self, system: str, user: str) -> str:
        return self._fn(system, user)


class HarfBuzzWasmProvider:
    """Opt-in adapter for a separately built llama.ttf/HarfBuzz-WASM bridge.

    The bridge is an external, locally installed executable. It receives one
    JSON object on stdin: {"system": "...", "user": "..."} and must write one
    JSON object to stdout: {"text": "..."}.

    This adapter does not implement HarfBuzz shaping or WASM execution itself.
    It deliberately avoids shell evaluation, network access, LD_PRELOAD, and
    implicit downloads. The bridge must be built and audited separately.
    """

    MAX_INPUT_CHARS = 32_768
    MAX_OUTPUT_CHARS = 65_536

    def __init__(self, runner: str | None = None, timeout: float | None = None):
        configured = runner or SETTINGS.llama_ttf_runner
        if not configured:
            raise RuntimeError(
                "BOS_PROVIDER=llama_ttf requires BOS_LLAMA_TTF_RUNNER to name "
                "an installed local bridge executable."
            )
        self.runner = Path(configured).expanduser()
        self.timeout = timeout if timeout is not None else SETTINGS.llama_ttf_timeout
        if not self.runner.is_absolute():
            raise ValueError("BOS_LLAMA_TTF_RUNNER must be an absolute path.")
        if (
            self.runner.is_symlink()
            or not self.runner.is_file()
            or not os.access(self.runner, os.X_OK)
        ):
            raise RuntimeError(
                f"llama.ttf bridge must be a non-symlink executable regular file: {self.runner}"
            )
        self.runner = self.runner.resolve(strict=True)
        if not 0 < self.timeout <= 120:
            raise ValueError("llama.ttf bridge timeout must be in (0, 120] seconds.")

    def complete(self, system: str, user: str) -> str:
        if len(system) + len(user) > self.MAX_INPUT_CHARS:
            raise ValueError("llama.ttf request exceeds the configured input limit.")

        payload = json.dumps(
            {"system": system, "user": user},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        # Pass only basic process environment values. In particular, API keys
        # and other application secrets are not inherited by the bridge.
        env = {
            key: os.environ[key]
            for key in ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")
            if key in os.environ
        }
        try:
            result = subprocess.run(
                [str(self.runner)],
                input=payload,
                text=True,
                capture_output=True,
                timeout=self.timeout,
                check=False,
                cwd=str(self.runner.parent),
                env=env,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("llama.ttf bridge timed out.") from exc
        except OSError as exc:
            raise RuntimeError("Unable to execute the llama.ttf bridge.") from exc

        if result.returncode != 0:
            detail = result.stderr.strip()[:500]
            raise RuntimeError(
                f"llama.ttf bridge exited with status {result.returncode}"
                + (f": {detail}" if detail else ".")
            )
        if len(result.stdout) > self.MAX_OUTPUT_CHARS:
            raise RuntimeError("llama.ttf bridge output exceeds the response limit.")
        try:
            response = json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            raise RuntimeError("llama.ttf bridge returned invalid JSON.") from exc
        text = response.get("text") if isinstance(response, dict) else None
        if not isinstance(text, str) or not text.strip():
            raise RuntimeError("llama.ttf bridge response must contain non-empty text.")
        return text


class OpenAICompatibleProvider:
    """OpenAI-compatible chat completions (OpenAI, Azure, local servers)."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ):
        try:
            from openai import OpenAI
        except ImportError as exc:
            raise ImportError(
                "Install the optional extra: pip install 'body-of-secrets[openai]'"
            ) from exc

        self._client = OpenAI(
            api_key=api_key or SETTINGS.openai_api_key,
            base_url=base_url or SETTINGS.openai_base_url,
        )
        self.model = model or SETTINGS.model
        self.max_tokens = max_tokens or SETTINGS.max_tokens
        self.temperature = temperature if temperature is not None else SETTINGS.temperature

    def complete(self, system: str, user: str) -> str:
        response = self._client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        content = response.choices[0].message.content
        return content or ""


class AnthropicProvider:
    """Anthropic Messages API (Claude)."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ):
        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise ImportError(
                "Install the optional extra: pip install 'body-of-secrets[anthropic]'"
            ) from exc

        self._client = Anthropic(api_key=api_key or SETTINGS.anthropic_api_key)
        self.model = model or SETTINGS.anthropic_model
        self.max_tokens = max_tokens or SETTINGS.max_tokens
        self.temperature = temperature if temperature is not None else SETTINGS.temperature

    def complete(self, system: str, user: str) -> str:
        message = self._client.messages.create(
            model=self.model,
            max_tokens=self.max_tokens,
            temperature=self.temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        parts = [block.text for block in message.content if hasattr(block, "text")]
        return "\n".join(parts)


def default_provider() -> LLMProvider:
    """Select a provider based on explicit environment configuration."""
    preferred = (SETTINGS.preferred_provider or "").lower()

    if preferred == "llama_ttf":
        return HarfBuzzWasmProvider()
    if preferred == "llama_cpp_server":
        required = {
            "BOS_LLAMA_CPP_MANIFEST": SETTINGS.llama_cpp_manifest,
            "BOS_LLAMA_CPP_MODEL_PATH": SETTINGS.llama_cpp_model_path,
            "BOS_LLAMA_CPP_ARTIFACT_ID": SETTINGS.llama_cpp_artifact_id,
            "BOS_LLAMA_CPP_TRUSTED_SHA256": SETTINGS.llama_cpp_trusted_sha256,
            "BOS_LLAMA_CPP_SERVED_MODEL_ID": SETTINGS.llama_cpp_served_model_id,
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise RuntimeError(
                "BOS_PROVIDER=llama_cpp_server requires: " + ", ".join(missing)
            )
        from body_of_secrets.brain.llama_cpp_provider import VerifiedLlamaCppServerProvider

        return VerifiedLlamaCppServerProvider(
            manifest_path=SETTINGS.llama_cpp_manifest,
            model_path=SETTINGS.llama_cpp_model_path,
            artifact_id=SETTINGS.llama_cpp_artifact_id,
            trusted_sha256=SETTINGS.llama_cpp_trusted_sha256,
            served_model_id=SETTINGS.llama_cpp_served_model_id,
            base_url=SETTINGS.llama_cpp_base_url,
            max_tokens=SETTINGS.llama_cpp_max_tokens,
            temperature=SETTINGS.llama_cpp_temperature,
            timeout=SETTINGS.llama_cpp_timeout,
        )
    if preferred == "offline_cpp":
        if not SETTINGS.offline_cpp_library or not SETTINGS.offline_cpp_model:
            raise RuntimeError(
                "BOS_PROVIDER=offline_cpp requires BOS_OFFLINE_CPP_LIBRARY and "
                "BOS_OFFLINE_CPP_MODEL to name installed local artifacts."
            )
        from body_of_secrets.brain.offline_cpp_provider import OfflineCppProvider

        return OfflineCppProvider(
            SETTINGS.offline_cpp_library,
            SETTINGS.offline_cpp_model,
            max_tokens=SETTINGS.offline_cpp_max_tokens,
            context_limit=SETTINGS.offline_cpp_context_limit,
            threads=SETTINGS.offline_cpp_threads,
        )
    if preferred == "anthropic" and SETTINGS.anthropic_api_key:
        return AnthropicProvider()
    if preferred == "openai" and SETTINGS.openai_api_key:
        return OpenAICompatibleProvider()

    if SETTINGS.openai_api_key:
        return OpenAICompatibleProvider()
    if SETTINGS.anthropic_api_key:
        return AnthropicProvider()

    raise RuntimeError(
        "No LLM provider configured. Set OPENAI_API_KEY or ANTHROPIC_API_KEY, "
        "or pass a custom LLMProvider to Engine(provider=...)."
    )
