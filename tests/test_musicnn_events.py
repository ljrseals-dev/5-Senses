"""Tests for the pure MusicNN-to-Cortex event adapter."""
from __future__ import annotations

from dataclasses import dataclass

import pytest

from body_of_secrets.sensory.musicnn_events import musicnn_analysis_to_event


@dataclass
class Score:
    label: str
    probability: float


@dataclass
class Analysis:
    mean_scores: tuple[Score, ...]
    mean_probabilities: tuple[float, ...]
    patch_count: int = 2


def sample_analysis(**overrides: object) -> Analysis:
    values: dict[str, object] = {
        "mean_scores": (Score("speech", 0.91), Score("music", 0.73)),
        "mean_probabilities": tuple([0.1] * 50),
        "patch_count": 2,
    }
    values.update(overrides)
    return Analysis(**values)  # type: ignore[arg-type]


def test_musicnn_output_becomes_unknown_audio_event() -> None:
    event = musicnn_analysis_to_event(
        sample_analysis(),
        event_id="ears-0001",
        observed_at="2026-12-14T12:00:00Z",
        source="local-file:recording.wav",
        content_sha256="b" * 64,
        payload_ref="audio/recording.wav",
    )

    assert event.modality == "audio"
    assert event.producer == "5-senses-musicnn/1"
    assert event.truth_status == "UNKNOWN"
    assert event.confidence is None
    assert event.content_sha256 == "b" * 64
    assert event.payload_ref == "audio/recording.wav"
    assert event.features["candidate_tags"] == [
        {"label": "speech", "probability": 0.91},
        {"label": "music", "probability": 0.73},
    ]
    assert event.features["tag_quality_validated"] is False
    assert event.features["numerical_equivalence_verified"] is False


@pytest.mark.parametrize("patch_count", [0, -1, True, 1.5])
def test_rejects_invalid_patch_count(patch_count: object) -> None:
    with pytest.raises(ValueError, match="patch_count"):
        musicnn_analysis_to_event(
            sample_analysis(patch_count=patch_count),
            event_id="e",
            observed_at="2026-12-14T12:00:00Z",
            source="test",
        )


def test_rejects_wrong_probability_vector_length() -> None:
    with pytest.raises(ValueError, match="exactly 50"):
        musicnn_analysis_to_event(
            sample_analysis(mean_probabilities=(0.5,)),
            event_id="e",
            observed_at="2026-12-14T12:00:00Z",
            source="test",
        )


def test_rejects_non_finite_or_out_of_range_probabilities() -> None:
    for probability in (float("nan"), float("inf"), -0.1, 1.1):
        with pytest.raises(ValueError, match="probabilities"):
            musicnn_analysis_to_event(
                sample_analysis(mean_probabilities=tuple([probability] + [0.5] * 49)),
                event_id="e",
                observed_at="2026-12-14T12:00:00Z",
                source="test",
            )


def test_event_metadata_is_validated_by_canonical_contract() -> None:
    with pytest.raises(ValueError, match="timezone"):
        musicnn_analysis_to_event(
            sample_analysis(),
            event_id="e",
            observed_at="2026-12-14T12:00:00",
            source="test",
        )
