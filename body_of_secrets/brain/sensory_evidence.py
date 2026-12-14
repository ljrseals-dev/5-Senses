"""Pure bridge from Cortex sensory events into Brain evidence records.

This module preserves observation provenance. It does not read payload references,
persist observations, call models, or promote model output to verified facts.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping

from body_of_secrets.sensory.events import SensoryEvent


@dataclass(frozen=True)
class SensoryEvidence:
    """A Brain-facing, provenance-preserving view of one sensory observation."""

    event_id: str
    modality: str
    observed_at: str
    source: str
    producer: str
    truth_status: str
    confidence: float | None
    content_sha256: str | None
    payload_ref: str | None
    features: Mapping[str, Any]
    evidence_kind: str = "SENSORY_OBSERVATION"

    @classmethod
    def from_event(
        cls, event: SensoryEvent | Mapping[str, Any]
    ) -> "SensoryEvidence":
        """Validate and translate an event without dereferencing its payload."""
        validated = (
            event if isinstance(event, SensoryEvent)
            else SensoryEvent.from_dict(event)
        )
        return cls(
            event_id=validated.event_id,
            modality=validated.modality,
            observed_at=validated.observed_at,
            source=validated.source,
            producer=validated.producer,
            truth_status=validated.truth_status,
            confidence=validated.confidence,
            content_sha256=validated.content_sha256,
            payload_ref=validated.payload_ref,
            features=dict(validated.features),
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible Brain evidence record."""
        return {
            "evidence_kind": self.evidence_kind,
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


def ingest_sensory_event(
    event: SensoryEvent | Mapping[str, Any],
) -> SensoryEvidence:
    """Translate one validated event into Brain evidence; no storage or inference."""
    return SensoryEvidence.from_event(event)
