"""Translate MusicNN analysis output into an UNKNOWN Cortex audio event.

This adapter is intentionally independent of the optional torch/torchaudio stack.
It accepts the structural MusicNNAnalysis interface and never reads audio files,
loads checkpoints, records microphones, or treats predictions as verified facts.
"""
from __future__ import annotations

import math
from typing import Protocol, Sequence

from .events import SensoryEvent


class _TagScore(Protocol):
    label: str
    probability: float


class _MusicNNAnalysis(Protocol):
    mean_scores: Sequence[_TagScore]
    mean_probabilities: Sequence[float]
    patch_count: int


def musicnn_analysis_to_event(
    analysis: _MusicNNAnalysis,
    *,
    event_id: str,
    observed_at: str,
    source: str,
    content_sha256: str | None = None,
    payload_ref: str | None = None,
) -> SensoryEvent:
    """Create one audio event from an existing analysis, preserving UNKNOWN status."""
    if isinstance(analysis.patch_count, bool) or not isinstance(analysis.patch_count, int):
        raise ValueError("patch_count must be a positive integer")
    if analysis.patch_count < 1:
        raise ValueError("patch_count must be a positive integer")

    probabilities = list(analysis.mean_probabilities)
    if len(probabilities) != 50:
        raise ValueError("mean_probabilities must contain exactly 50 MSD tag scores")
    for probability in probabilities:
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise ValueError("mean probabilities must be finite numbers in [0, 1]")
        if not math.isfinite(float(probability)) or not 0.0 <= float(probability) <= 1.0:
            raise ValueError("mean probabilities must be finite numbers in [0, 1]")

    candidates: list[dict[str, object]] = []
    for score in analysis.mean_scores:
        label = score.label
        probability = score.probability
        if not isinstance(label, str) or not label.strip():
            raise ValueError("candidate tag labels must be non-empty strings")
        if isinstance(probability, bool) or not isinstance(probability, (int, float)):
            raise ValueError("candidate probabilities must be finite numbers in [0, 1]")
        if not math.isfinite(float(probability)) or not 0.0 <= float(probability) <= 1.0:
            raise ValueError("candidate probabilities must be finite numbers in [0, 1]")
        candidates.append({"label": label, "probability": float(probability)})

    return SensoryEvent(
        event_id=event_id,
        modality="audio",
        observed_at=observed_at,
        source=source,
        producer="5-senses-musicnn/1",
        truth_status="UNKNOWN",
        confidence=None,
        content_sha256=content_sha256,
        payload_ref=payload_ref,
        features={
            "model": "MSD MusicNN standard",
            "patch_count": analysis.patch_count,
            "candidate_tags": candidates,
            "tag_quality_validated": False,
            "numerical_equivalence_verified": False,
            "preprocessing_parity_verified": False,
        },
    )
