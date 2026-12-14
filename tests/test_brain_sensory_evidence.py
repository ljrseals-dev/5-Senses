"""Tests for the pure Cortex sensory-event to Brain-evidence bridge."""
from __future__ import annotations

import pytest

from body_of_secrets.brain.sensory_evidence import (
    SensoryEvidence,
    ingest_sensory_event,
)
from body_of_secrets.sensory.events import SensoryEvent


def sample_event(**overrides: object) -> SensoryEvent:
    values: dict[str, object] = {
        "event_id": "audio-001",
        "modality": "audio",
        "observed_at": "2026-12-14T12:00:00Z",
        "source": "local-file:recording.wav",
        "producer": "ears/musicnn-adapter/1",
        "truth_status": "UNKNOWN",
        "confidence": 0.91,
        "content_sha256": "a" * 64,
        "payload_ref": "audio/recording.wav",
        "features": {"candidate_tags": ["speech"], "patch_count": 3},
    }
    values.update(overrides)
    return SensoryEvent(**values)  # type: ignore[arg-type]


def test_bridge_preserves_event_provenance_and_features() -> None:
    event = sample_event()
    evidence = ingest_sensory_event(event)

    assert isinstance(evidence, SensoryEvidence)
    assert evidence.event_id == event.event_id
    assert evidence.modality == "audio"
    assert evidence.source == event.source
    assert evidence.producer == event.producer
    assert evidence.content_sha256 == event.content_sha256
    assert evidence.payload_ref == event.payload_ref
    assert evidence.features == event.features
    assert evidence.truth_status == "UNKNOWN"
    assert evidence.evidence_kind == "SENSORY_OBSERVATION"


def test_bridge_accepts_serialized_event_and_emits_json_record() -> None:
    record = ingest_sensory_event(sample_event().to_dict()).to_dict()

    assert record["event_id"] == "audio-001"
    assert record["truth_status"] == "UNKNOWN"
    assert record["features"]["candidate_tags"] == ["speech"]
    assert record["evidence_kind"] == "SENSORY_OBSERVATION"


def test_bridge_rejects_invalid_event_mapping() -> None:
    with pytest.raises(ValueError, match="missing event fields"):
        ingest_sensory_event({"event_id": "incomplete"})


def test_bridge_does_not_promote_model_predictions_to_verified() -> None:
    evidence = ingest_sensory_event(
        sample_event(producer="model/adapter", truth_status="UNKNOWN")
    )

    assert evidence.truth_status == "UNKNOWN"
    assert "VERIFIED" not in evidence.to_dict().values()


def test_bridge_does_not_open_payload_reference() -> None:
    # A local reference is transported as provenance only; this function never reads it.
    evidence = ingest_sensory_event(sample_event(payload_ref="not-opened/file.wav"))

    assert evidence.payload_ref == "not-opened/file.wav"
