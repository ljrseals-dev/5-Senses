"""Tests for the versioned, modality-neutral sensory event contract."""
from __future__ import annotations

import pytest

from body_of_secrets.sensory.events import SCHEMA_VERSION, SensoryEvent


def valid_event(**overrides: object) -> SensoryEvent:
    values: dict[str, object] = {
        "event_id": "evt-0001",
        "modality": "vision",
        "observed_at": "2026-12-14T12:00:00Z",
        "source": "camera:front",
        "producer": "test-adapter/1",
        "truth_status": "UNKNOWN",
        "confidence": 0.75,
        "features": {"objects": ["cup"], "frame_index": 12},
    }
    values.update(overrides)
    return SensoryEvent(**values)  # type: ignore[arg-type]


def test_event_round_trip_preserves_schema_and_provenance() -> None:
    event = valid_event(content_sha256="a" * 64, payload_ref="captures/frame-12.png")
    restored = SensoryEvent.from_dict(event.to_dict())
    assert restored == event
    assert restored.schema_version == SCHEMA_VERSION
    assert restored.source == "camera:front"


@pytest.mark.parametrize("modality", ["vision", "audio", "text", "touch", "proprioception", "vestibular"])
def test_supported_modalities(modality: str) -> None:
    assert valid_event(modality=modality).modality == modality


def test_rejects_unknown_modality_and_truth_status() -> None:
    with pytest.raises(ValueError, match="unsupported modality"):
        valid_event(modality="smell")
    with pytest.raises(ValueError, match="unsupported truth_status"):
        valid_event(truth_status="VERIFIED")


@pytest.mark.parametrize("timestamp", ["2026-12-14T12:00:00", "not-a-date"])
def test_timestamp_requires_iso8601_timezone(timestamp: str) -> None:
    with pytest.raises(ValueError):
        valid_event(observed_at=timestamp)


@pytest.mark.parametrize("confidence", [-0.1, 1.1, True])
def test_confidence_is_bounded_numeric(confidence: object) -> None:
    with pytest.raises(ValueError, match="confidence"):
        valid_event(confidence=confidence)


def test_rejects_bad_digest_and_remote_payload_reference() -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        valid_event(content_sha256="not-a-digest")
    with pytest.raises(ValueError, match="local relative"):
        valid_event(payload_ref="https://example.invalid/frame.png")


def test_rejects_unknown_fields_and_missing_required_fields() -> None:
    with pytest.raises(ValueError, match="unknown event fields"):
        SensoryEvent.from_dict({**valid_event().to_dict(), "unreviewed": True})
    with pytest.raises(ValueError, match="missing event fields"):
        SensoryEvent.from_dict({"event_id": "evt"})
