"""Versioned, modality-neutral sensory event contract.

This module is deliberately dependency-free. It transports observations; it does not
open devices, read payload references, call providers, or assert that an observation
is true.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import re
from typing import Any, Mapping

SCHEMA_VERSION = "cortex.sensory-event/v1"
MODALITIES = frozenset(
    {"vision", "audio", "text", "touch", "proprioception", "vestibular"}
)
TRUTH_STATUSES = frozenset(
    {"OFFICIAL", "CONSENSUS", "PLAUSIBLE", "SPECULATIVE", "UNKNOWN"}
)
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _non_empty(value: Any, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string")
    return value


def _validate_json_value(value: Any, path: str = "metadata") -> None:
    if value is None or isinstance(value, (str, bool, int, float)):
        if isinstance(value, float):
            import math

            if not math.isfinite(value):
                raise ValueError(f"{path} contains a non-finite number")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} keys must be strings")
            _validate_json_value(item, f"{path}.{key}")
        return
    raise ValueError(f"{path} must contain JSON-compatible values")


@dataclass(frozen=True)
class SensoryEvent:
    """A timestamped observation with explicit source and truth-status metadata."""

    event_id: str
    modality: str
    observed_at: str
    source: str
    producer: str
    truth_status: str = "UNKNOWN"
    confidence: float | None = None
    content_sha256: str | None = None
    payload_ref: str | None = None
    features: Mapping[str, Any] = field(default_factory=dict)
    schema_version: str = SCHEMA_VERSION

    def __post_init__(self) -> None:
        _non_empty(self.event_id, "event_id")
        _non_empty(self.source, "source")
        _non_empty(self.producer, "producer")
        if self.schema_version != SCHEMA_VERSION:
            raise ValueError(f"unsupported schema_version: {self.schema_version}")
        if self.modality not in MODALITIES:
            raise ValueError(f"unsupported modality: {self.modality}")
        if self.truth_status not in TRUTH_STATUSES:
            raise ValueError(f"unsupported truth_status: {self.truth_status}")

        _non_empty(self.observed_at, "observed_at")
        try:
            parsed = datetime.fromisoformat(self.observed_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("observed_at must be an ISO-8601 timestamp") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("observed_at must include a timezone offset")

        if self.confidence is not None:
            if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
                raise ValueError("confidence must be a number between 0 and 1")
            if not 0.0 <= self.confidence <= 1.0:
                raise ValueError("confidence must be a number between 0 and 1")

        if self.content_sha256 is not None and not _SHA256_RE.fullmatch(self.content_sha256):
            raise ValueError("content_sha256 must be a lowercase SHA-256 hex digest")

        if self.payload_ref is not None:
            _non_empty(self.payload_ref, "payload_ref")
            if self.payload_ref.startswith(("/", "\\\\")) or "://" in self.payload_ref:
                raise ValueError("payload_ref must be a local relative reference, not a URL or absolute path")

        if not isinstance(self.features, Mapping):
            raise ValueError("features must be a mapping")
        _validate_json_value(dict(self.features))

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible copy of this event."""
        return {
            "schema_version": self.schema_version,
            "event_id": self.event_id,
            "modality": self.modality,
            "observed_at": self.observed_at,
            "source": self.source,
            "producer": self.producer,
            "truth_status": self.truth_status,
            "confidence": self.confidence,
            "content_sha256": self.content_sha256,
            "payload_ref": self.payload_ref,
            "features": dict(self.features),
        }

    @classmethod
    def from_dict(cls, value: Mapping[str, Any]) -> "SensoryEvent":
        """Parse a strict v1 event; unknown fields are rejected, not silently dropped."""
        if not isinstance(value, Mapping):
            raise ValueError("event must be a mapping")
        allowed = {
            "schema_version", "event_id", "modality", "observed_at", "source",
            "producer", "truth_status", "confidence", "content_sha256",
            "payload_ref", "features",
        }
        unknown = set(value) - allowed
        if unknown:
            raise ValueError(f"unknown event fields: {', '.join(sorted(unknown))}")
        required = {"event_id", "modality", "observed_at", "source", "producer"}
        missing = required - set(value)
        if missing:
            raise ValueError(f"missing event fields: {', '.join(sorted(missing))}")
        return cls(**dict(value))
