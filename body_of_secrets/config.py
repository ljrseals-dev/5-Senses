"""Environment-driven configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class Settings:
    model: str
    max_tokens: int
    temperature: float
    openai_api_key: str | None
    openai_base_url: str | None
    anthropic_api_key: str | None
    anthropic_model: str | None
    preferred_provider: str | None
    llama_ttf_runner: str | None
    llama_ttf_timeout: float
    offline_cpp_library: str | None
    offline_cpp_model: str | None
    offline_cpp_max_tokens: int
    offline_cpp_context_limit: int | None
    offline_cpp_threads: int
    llama_cpp_manifest: str | None
    llama_cpp_model_path: str | None
    llama_cpp_artifact_id: str | None
    llama_cpp_trusted_sha256: str | None
    llama_cpp_served_model_id: str | None
    llama_cpp_base_url: str
    llama_cpp_max_tokens: int
    llama_cpp_temperature: float
    llama_cpp_timeout: float

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            model=os.getenv("BOS_MODEL", "gpt-4o"),
            max_tokens=int(os.getenv("BOS_MAX_TOKENS", "2048")),
            temperature=float(os.getenv("BOS_TEMPERATURE", "0.3")),
            openai_api_key=os.getenv("OPENAI_API_KEY"),
            openai_base_url=os.getenv("OPENAI_BASE_URL"),
            anthropic_api_key=os.getenv("ANTHROPIC_API_KEY"),
            anthropic_model=os.getenv("BOS_ANTHROPIC_MODEL", "claude-sonnet-4-20250514"),
            preferred_provider=os.getenv("BOS_PROVIDER"),
            llama_ttf_runner=os.getenv("BOS_LLAMA_TTF_RUNNER"),
            llama_ttf_timeout=float(os.getenv("BOS_LLAMA_TTF_TIMEOUT", "60")),
            offline_cpp_library=os.getenv("BOS_OFFLINE_CPP_LIBRARY"),
            offline_cpp_model=os.getenv("BOS_OFFLINE_CPP_MODEL"),
            offline_cpp_max_tokens=int(os.getenv("BOS_OFFLINE_CPP_MAX_TOKENS", "256")),
            offline_cpp_context_limit=(
                int(os.environ["BOS_OFFLINE_CPP_CONTEXT_LIMIT"])
                if os.getenv("BOS_OFFLINE_CPP_CONTEXT_LIMIT") else None
            ),
            offline_cpp_threads=int(os.getenv("BOS_OFFLINE_CPP_THREADS", "1")),
            llama_cpp_manifest=os.getenv("BOS_LLAMA_CPP_MANIFEST"),
            llama_cpp_model_path=os.getenv("BOS_LLAMA_CPP_MODEL_PATH"),
            llama_cpp_artifact_id=os.getenv("BOS_LLAMA_CPP_ARTIFACT_ID"),
            llama_cpp_trusted_sha256=os.getenv("BOS_LLAMA_CPP_TRUSTED_SHA256"),
            llama_cpp_served_model_id=os.getenv("BOS_LLAMA_CPP_SERVED_MODEL_ID"),
            llama_cpp_base_url=os.getenv(
                "BOS_LLAMA_CPP_BASE_URL", "http://127.0.0.1:8080/v1"
            ),
            llama_cpp_max_tokens=int(os.getenv("BOS_LLAMA_CPP_MAX_TOKENS", "512")),
            llama_cpp_temperature=float(os.getenv("BOS_LLAMA_CPP_TEMPERATURE", "0.2")),
            llama_cpp_timeout=float(os.getenv("BOS_LLAMA_CPP_TIMEOUT", "120")),
        )


SETTINGS = Settings.from_env()
