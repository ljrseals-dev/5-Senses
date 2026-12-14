"""Tests for conservative Cortex temporal alignment."""
from __future__ import annotations

import pytest

from body_of_secrets.sensory.events import SensoryEvent
from body_of_secrets.sensory.temporal_alignment import align_cross_modal_events


def event(event_id: str, modality: str, observed_at: str) -> SensoryEvent:
    return SensoryEvent(
        event_id=event_id,
        modality=modality,
        observed_at=observed_at,
        source="fixture",
        producer="test",
        truth_status="UNKNOWN",
        confidence=None,
    )


def test_groups_distinct_modalities_inside_bounded_window() -> None:
    result = align_cross_modal_events(
        [
            event("vision-1", "vision", "2026-12-14T12:00:00Z"),
            event("audio-1", "audio", "2026-12-14T12:00:00.500Z"),
        ],
        window_seconds=1.0,
    )

    assert len(result.associations) == 1
    group = result.associations[0]
    assert group.event_ids == ("vision-1", "audio-1")
    assert group.modalities == ("audio", "vision")
    assert group.truth_status == "UNKNOWN"
    assert group.confidence is None
    assert result.unaligned_event_ids == ()


def test_does_not_join_events_outside_window() -> None:
    result = align_cross_modal_events(
        [
            event("vision-1", "vision", "2026-12-14T12:00:00Z"),
            event("audio-1", "audio", "2026-12-14T12:00:02Z"),
        ],
        window_seconds=1.0,
    )

    assert result.associations == ()
    assert result.unaligned_event_ids == ("vision-1", "audio-1")


def test_same_modality_bucket_is_not_cross_modal_association() -> None:
    result = align_cross_modal_events(
        [
            event("audio-1", "audio", "2026-12-14T12:00:00Z"),
            event("audio-2", "audio", "2026-12-14T12:00:00.200Z"),
        ],
        window_seconds=1.0,
    )

    assert result.associations == ()
    assert result.unaligned_event_ids == ("audio-1", "audio-2")


def test_normalizes_offsets_to_utc_and_sorts_deterministically() -> None:
    result = align_cross_modal_events(
        [
            event("vision-1", "vision", "2026-12-14T07:00:00-05:00"),
            event("audio-1", "audio", "2026-12-14T12:00:00Z"),
        ],
        window_seconds=0.0,
    )

    assert result.associations[0].start_at == "2026-12-14T12:00:00Z"
    assert result.associations[0].end_at == "2026-12-14T12:00:00Z"


def test_rejects_duplicate_ids_and_invalid_windows() -> None:
    duplicate = event("same", "vision", "2026-12-14T12:00:00Z")
    with pytest.raises(ValueError, match="unique"):
        align_cross_modal_events([duplicate, duplicate])
    with pytest.raises(ValueError, match="non-negative"):
        align_cross_modal_events([], window_seconds=-1)
    with pytest.raises(ValueError, match="finite"):
        align_cross_modal_events([], window_seconds=float("nan"))


def test_mapping_events_are_validated_by_canonical_contract() -> None:
    with pytest.raises(ValueError, match="missing event fields"):
        align_cross_modal_events([{"event_id": "incomplete"}])
