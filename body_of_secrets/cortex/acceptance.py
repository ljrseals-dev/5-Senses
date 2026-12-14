"""Offline, dependency-injected acceptance flow for Project Cortex.

This module composes the local 5-Senses pipeline with explicit downstream
adapters. It never imports the memory-agent or Apple Cider repositories.
"""
from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any, Callable, Iterable, Mapping

from body_of_secrets.brain.sensory_evidence import SensoryEvidence, ingest_sensory_event
from body_of_secrets.sensory.conflict_reporting import (
    ConflictReport,
    report_feature_disagreements,
)
from body_of_secrets.sensory.events import SensoryEvent
from body_of_secrets.sensory.temporal_alignment import (
    TemporalAlignment,
    align_cross_modal_events,
)


EventInput = SensoryEvent | Mapping[str, Any]
EventAdapter = Callable[[dict[str, Any]], Any]
WorkOrderAdapter = Callable[[list[str]], Any]
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class CortexAcceptanceResult:
    """Observable outputs from one explicitly invoked acceptance run."""

    alignment: TemporalAlignment
    conflict_report: ConflictReport
    brain_evidence: tuple[SensoryEvidence, ...]
    memory_results: tuple[Any, ...]
    evidence_receipts: tuple[Any, ...]
    work_order: Any


def _event(value: EventInput) -> SensoryEvent:
    return value if isinstance(value, SensoryEvent) else SensoryEvent.from_dict(value)


def _read_field(value: Any, name: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)


def _state_value(work_order: Any) -> Any:
    state = _read_field(work_order, "state")
    return getattr(state, "value", state)


def run_cortex_acceptance(
    events: Iterable[EventInput],
    *,
    comparison_keys: Iterable[str],
    evidence_ingest: EventAdapter,
    stage_work_order: WorkOrderAdapter,
    memory_ingest: EventAdapter | None = None,
    enable_memory_ingest: bool = False,
    window_seconds: float = 1.0,
) -> CortexAcceptanceResult:
    """Run a bounded offline acceptance flow through injected downstream adapters.

    Memory persistence is disabled by default and requires both an explicit
    enable flag and a supplied callback. Evidence ingestion and work-order
    staging are explicit required callbacks. The staging callback must map to
    Apple Cider's CREATED-only stage operation, not its dispatch operation.
    """
    parsed = tuple(_event(item) for item in events)
    if not parsed:
        raise ValueError("events must contain at least one sensory event")
    event_ids = [item.event_id for item in parsed]
    if len(event_ids) != len(set(event_ids)):
        raise ValueError("event_id values must be unique")
    if not callable(evidence_ingest):
        raise ValueError("evidence_ingest must be callable")
    if not callable(stage_work_order):
        raise ValueError("stage_work_order must be callable")
    if enable_memory_ingest and not callable(memory_ingest):
        raise ValueError("memory_ingest callback is required when memory ingestion is enabled")
    if not enable_memory_ingest and memory_ingest is not None:
        # Supplying a callback does not grant consent to persist sensory events.
        memory_results: tuple[Any, ...] = ()
    else:
        memory_results = ()

    alignment = align_cross_modal_events(parsed, window_seconds=window_seconds)
    conflict_report = report_feature_disagreements(
        alignment, parsed, comparison_keys=comparison_keys
    )
    brain_evidence = tuple(ingest_sensory_event(item) for item in parsed)

    if enable_memory_ingest:
        assert memory_ingest is not None
        memory_results = tuple(memory_ingest(item.to_dict()) for item in parsed)

    receipts = tuple(evidence_ingest(item.to_dict()) for item in parsed)
    evidence_ids: list[str] = []
    for receipt in receipts:
        evidence_id = _read_field(receipt, "evidence_id")
        digest = _read_field(receipt, "sha256")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("evidence adapter must return a non-empty evidence_id")
        if not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest):
            raise ValueError("evidence adapter must return a SHA-256 envelope digest")
        evidence_ids.append(evidence_id)

    if len(evidence_ids) != len(set(evidence_ids)):
        raise ValueError("evidence adapter returned duplicate evidence IDs")

    work_order = stage_work_order(evidence_ids)
    if _state_value(work_order) != "created":
        raise RuntimeError("work-order adapter must return a CREATED work order")

    return CortexAcceptanceResult(
        alignment=alignment,
        conflict_report=conflict_report,
        brain_evidence=brain_evidence,
        memory_results=memory_results,
        evidence_receipts=receipts,
        work_order=work_order,
    )
