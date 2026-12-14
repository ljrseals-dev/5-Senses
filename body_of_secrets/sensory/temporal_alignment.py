"""Conservative temporal alignment for Cortex cross-modal observations.

This module groups already validated events by a bounded time window. Temporal
proximity is not treated as semantic agreement, causation, or verification.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import math
from typing import Any, Iterable, Mapping

from .events import SensoryEvent


@dataclass(frozen=True)
class TemporalAssociation:
    """A bounded temporal cluster containing at least two distinct modalities."""

    association_id: str
    event_ids: tuple[str, ...]
    modalities: tuple[str, ...]
    start_at: str
    end_at: str
    window_seconds: float
    method: str = "bounded_temporal_proximity"
    truth_status: str = "UNKNOWN"
    confidence: None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "association_id": self.association_id,
            "event_ids": list(self.event_ids),
            "modalities": list(self.modalities),
            "start_at": self.start_at,
            "end_at": self.end_at,
            "window_seconds": self.window_seconds,
            "method": self.method,
            "truth_status": self.truth_status,
            "confidence": self.confidence,
        }


@dataclass(frozen=True)
class TemporalAlignment:
    associations: tuple[TemporalAssociation, ...]
    unaligned_event_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "associations": [item.to_dict() for item in self.associations],
            "unaligned_event_ids": list(self.unaligned_event_ids),
        }


def _coerce_event(value: SensoryEvent | Mapping[str, Any]) -> SensoryEvent:
    if isinstance(value, SensoryEvent):
        return value
    return SensoryEvent.from_dict(value)


def align_cross_modal_events(
    events: Iterable[SensoryEvent | Mapping[str, Any]],
    *,
    window_seconds: float = 1.0,
) -> TemporalAlignment:
    """Create non-overlapping temporal associations without semantic inference.

    Events are sorted by UTC observation time then event ID. Each bucket is
    anchored at its earliest event and cannot span more than window_seconds.
    Only buckets with at least two distinct modalities become associations;
    all other event IDs are reported as unaligned. Duplicate event IDs are
    rejected so provenance cannot be silently collapsed.
    """
    if isinstance(window_seconds, bool) or not isinstance(window_seconds, (int, float)):
        raise ValueError("window_seconds must be a finite non-negative number")
    window = float(window_seconds)
    if not math.isfinite(window) or window < 0:
        raise ValueError("window_seconds must be a finite non-negative number")

    parsed = [_coerce_event(value) for value in events]
    ids = [event.event_id for event in parsed]
    if len(ids) != len(set(ids)):
        raise ValueError("event_id values must be unique within an alignment batch")

    timed: list[tuple[datetime, SensoryEvent]] = []
    for event in parsed:
        observed = datetime.fromisoformat(event.observed_at.replace("Z", "+00:00"))
        timed.append((observed.astimezone(timezone.utc), event))
    timed.sort(key=lambda item: (item[0], item[1].event_id))

    associations: list[TemporalAssociation] = []
    unaligned: list[str] = []
    index = 0
    while index < len(timed):
        anchor_time = timed[index][0]
        bucket: list[tuple[datetime, SensoryEvent]] = []
        while index < len(timed):
            current_time, current_event = timed[index]
            delta = (current_time - anchor_time).total_seconds()
            if delta > window:
                break
            bucket.append((current_time, current_event))
            index += 1

        modalities = tuple(sorted({event.modality for _, event in bucket}))
        if len(modalities) < 2:
            unaligned.extend(event.event_id for _, event in bucket)
            continue

        event_ids = tuple(event.event_id for _, event in bucket)
        start = bucket[0][0].isoformat().replace("+00:00", "Z")
        end = bucket[-1][0].isoformat().replace("+00:00", "Z")
        associations.append(
            TemporalAssociation(
                association_id="cortex-temporal:" + ":".join(event_ids),
                event_ids=event_ids,
                modalities=modalities,
                start_at=start,
                end_at=end,
                window_seconds=window,
            )
        )

    return TemporalAlignment(
        associations=tuple(associations),
        unaligned_event_ids=tuple(unaligned),
    )
