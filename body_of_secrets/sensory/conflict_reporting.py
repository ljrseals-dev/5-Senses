"""Conservative reporting of explicitly comparable sensory-feature disagreements.

A disagreement is a prompt for review, not evidence that either observation is
wrong. This module performs no semantic inference, truth promotion, or resolution.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any, Iterable, Mapping

from .events import SensoryEvent
from .temporal_alignment import TemporalAlignment


@dataclass(frozen=True)
class FeatureDisagreement:
    """Different supplied values for one caller-declared comparable feature."""

    disagreement_id: str
    association_id: str
    feature_key: str
    observations: tuple[tuple[str, Any], ...]
    event_ids: tuple[str, ...]
    status: str = "UNRESOLVED"
    truth_status: str = "UNKNOWN"
    confidence: None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "disagreement_id": self.disagreement_id,
            "association_id": self.association_id,
            "feature_key": self.feature_key,
            "observations": [
                {"event_id": event_id, "value": value}
                for event_id, value in self.observations
            ],
            "event_ids": list(self.event_ids),
            "status": self.status,
            "truth_status": self.truth_status,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class ConflictReport:
    """Unresolved metadata disagreements; never a verdict or truth assessment."""

    disagreements: tuple[FeatureDisagreement, ...]

    def to_dict(self) -> dict[str, Any]:
        return {"disagreements": [item.to_dict() for item in self.disagreements]}


def _coerce_event(value: SensoryEvent | Mapping[str, Any]) -> SensoryEvent:
    if isinstance(value, SensoryEvent):
        return value
    return SensoryEvent.from_dict(value)


def _canonical(value: Any) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def report_feature_disagreements(
    alignment: TemporalAlignment,
    events: Iterable[SensoryEvent | Mapping[str, Any]],
    *,
    comparison_keys: Iterable[str],
) -> ConflictReport:
    """Report differing values only for caller-declared comparable feature keys.

    A key must be explicitly named by the caller because identical key names do
    not prove that different producers use the same semantics. Only events in
    the supplied temporal associations are compared. Missing keys are skipped.
    A disagreement requires at least two present values and at least two
    distinct canonical JSON values. Output remains UNKNOWN and UNRESOLVED.
    """
    if not isinstance(alignment, TemporalAlignment):
        raise ValueError("alignment must be a TemporalAlignment")
    keys = tuple(comparison_keys)
    if not keys or any(not isinstance(key, str) or not key.strip() for key in keys):
        raise ValueError("comparison_keys must contain non-empty feature keys")
    if len(keys) != len(set(keys)):
        raise ValueError("comparison_keys must be unique")

    parsed = [_coerce_event(value) for value in events]
    by_id = {event.event_id: event for event in parsed}
    if len(by_id) != len(parsed):
        raise ValueError("event_id values must be unique within a conflict report")

    disagreements: list[FeatureDisagreement] = []
    for association in alignment.associations:
        missing_ids = [event_id for event_id in association.event_ids if event_id not in by_id]
        if missing_ids:
            raise ValueError(
                "alignment references events not supplied: " + ", ".join(missing_ids)
            )
        for key in keys:
            observations = tuple(
                (event_id, by_id[event_id].features[key])
                for event_id in association.event_ids
                if key in by_id[event_id].features
            )
            if len(observations) < 2:
                continue
            distinct = {_canonical(value) for _, value in observations}
            if len(distinct) < 2:
                continue
            event_ids = tuple(event_id for event_id, _ in observations)
            disagreements.append(
                FeatureDisagreement(
                    disagreement_id=(
                        f"cortex-disagreement:{association.association_id}:{key}"
                    ),
                    association_id=association.association_id,
                    feature_key=key,
                    observations=observations,
                    event_ids=event_ids,
                )
            )

    return ConflictReport(disagreements=tuple(disagreements))
