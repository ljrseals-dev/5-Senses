"""Tests for conservative Cortex feature-disagreement reporting."""
from __future__ import annotations

import pytest

from body_of_secrets.sensory.conflict_reporting import report_feature_disagreements
from body_of_secrets.sensory.events import SensoryEvent
from body_of_secrets.sensory.temporal_alignment import align_cross_modal_events


def event(event_id: str, modality: str, value: object) -> SensoryEvent:
    return SensoryEvent(
        event_id=event_id,
        modality=modality,
        observed_at="2026-12-14T12:00:00Z",
        source="fixture",
        producer="test",
        truth_status="UNKNOWN",
        confidence=None,
        features={"declared_state": value, "uncompared": "ignored"},
    )


def test_reports_only_explicitly_compared_disagreement_as_unresolved() -> None:
    vision = event("vision-1", "vision", "open")
    audio = event("audio-1", "audio", "closed")
    alignment = align_cross_modal_events([vision, audio])

    report = report_feature_disagreements(
        alignment, [vision, audio], comparison_keys=["declared_state"]
    )

    assert len(report.disagreements) == 1
    item = report.disagreements[0]
    assert item.feature_key == "declared_state"
    # The temporal aligner orders equal-time events deterministically by ID.
    assert item.observations == (("audio-1", "closed"), ("vision-1", "open"))
    assert item.status == "UNRESOLVED"
    assert item.truth_status == "UNKNOWN"
    assert item.confidence is None


def test_equal_values_do_not_create_disagreement() -> None:
    first = event("vision-1", "vision", {"state": "same"})
    second = event("audio-1", "audio", {"state": "same"})
    alignment = align_cross_modal_events([first, second])

    report = report_feature_disagreements(
        alignment, [first, second], comparison_keys=["declared_state"]
    )

    assert report.disagreements == ()


def test_unlisted_feature_keys_are_never_compared() -> None:
    first = event("vision-1", "vision", "one")
    second = event("audio-1", "audio", "two")
    alignment = align_cross_modal_events([first, second])

    report = report_feature_disagreements(
        alignment, [first, second], comparison_keys=["uncompared"]
    )

    assert report.disagreements == ()


def test_missing_feature_on_one_event_is_not_a_conflict() -> None:
    first = event("vision-1", "vision", "one")
    second = event("audio-1", "audio", "two")
    second = SensoryEvent(
        event_id=second.event_id,
        modality=second.modality,
        observed_at=second.observed_at,
        source=second.source,
        producer=second.producer,
        features={},
    )
    alignment = align_cross_modal_events([first, second])

    report = report_feature_disagreements(
        alignment, [first, second], comparison_keys=["declared_state"]
    )

    assert report.disagreements == ()


def test_rejects_duplicate_ids_missing_association_events_and_bad_keys() -> None:
    first = event("vision-1", "vision", "one")
    second = event("audio-1", "audio", "two")
    alignment = align_cross_modal_events([first, second])

    with pytest.raises(ValueError, match="unique"):
        report_feature_disagreements(
            alignment, [first, first], comparison_keys=["declared_state"]
        )
    with pytest.raises(ValueError, match="not supplied"):
        report_feature_disagreements(
            alignment, [first], comparison_keys=["declared_state"]
        )
    with pytest.raises(ValueError, match="non-empty"):
        report_feature_disagreements(alignment, [first, second], comparison_keys=[])
    with pytest.raises(ValueError, match="unique"):
        report_feature_disagreements(
            alignment,
            [first, second],
            comparison_keys=["declared_state", "declared_state"],
        )
