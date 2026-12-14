"""Contract-level acceptance tests for the offline Project Cortex flow.

Downstream adapters are deterministic fakes. These tests do not claim that
separate repositories were installed or exercised in one Python process.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import hashlib
import json

import pytest

from body_of_secrets.cortex.acceptance import run_cortex_acceptance
from body_of_secrets.sensory.events import SensoryEvent


@dataclass(frozen=True)
class Receipt:
    evidence_id: str
    sha256: str


class State(str, Enum):
    CREATED = "created"
    DISPATCHED = "dispatched"


@dataclass
class FakeWorkOrder:
    state: State = State.CREATED
    evidence_refs: list[str] | None = None


class FakeEvidence:
    def __init__(self) -> None:
        self.receipts: list[Receipt] = []
        self.envelopes: list[dict] = []

    def ingest(self, event: dict) -> Receipt:
        envelope = json.dumps(
            event, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
        digest = hashlib.sha256(envelope).hexdigest()
        receipt = Receipt(f"ev-{digest[:16]}", digest)
        self.envelopes.append(event)
        self.receipts.append(receipt)
        return receipt


class FakeMemory:
    def __init__(self) -> None:
        self.events: list[dict] = []

    def on_sensory_event(self, event: dict) -> dict:
        self.events.append(event)
        return {"atom_id": f"cortex:{event['event_id']}"}


class FakeConductor:
    def __init__(self) -> None:
        self.staged: list[FakeWorkOrder] = []
        self.dispatch_calls = 0

    def stage(self, evidence_ids: list[str]) -> FakeWorkOrder:
        order = FakeWorkOrder(evidence_refs=list(evidence_ids))
        self.staged.append(order)
        return order

    def dispatch(self, _order: FakeWorkOrder) -> None:
        self.dispatch_calls += 1


def make_event(event_id: str, modality: str, state: str) -> SensoryEvent:
    return SensoryEvent(
        event_id=event_id,
        modality=modality,
        observed_at="2026-12-14T12:00:00Z",
        source=f"fixture:{modality}",
        producer=f"{modality}/fixture/1",
        truth_status="UNKNOWN",
        confidence=0.73,
        content_sha256="a" * 64,
        payload_ref=f"payload/{event_id}.bin",
        features={"declared_state": state},
    )


def test_full_flow_preserves_unknown_and_stops_at_created() -> None:
    events = [
        make_event("vision-1", "vision", "open"),
        make_event("audio-1", "audio", "closed"),
    ]
    evidence = FakeEvidence()
    memory = FakeMemory()
    conductor = FakeConductor()

    result = run_cortex_acceptance(
        events,
        comparison_keys=["declared_state"],
        evidence_ingest=evidence.ingest,
        stage_work_order=conductor.stage,
        memory_ingest=memory.on_sensory_event,
        enable_memory_ingest=True,
    )

    assert len(result.alignment.associations) == 1
    assert len(result.conflict_report.disagreements) == 1
    disagreement = result.conflict_report.disagreements[0]
    assert disagreement.status == "UNRESOLVED"
    assert disagreement.truth_status == "UNKNOWN"
    assert disagreement.confidence is None
    assert all(item.truth_status == "UNKNOWN" for item in result.brain_evidence)
    assert len(memory.events) == 2
    assert len(evidence.envelopes) == 2
    assert result.work_order.state is State.CREATED
    assert result.work_order.evidence_refs == [
        item.evidence_id for item in evidence.receipts
    ]
    assert conductor.dispatch_calls == 0


def test_memory_callback_is_not_called_without_explicit_opt_in() -> None:
    event = make_event("vision-1", "vision", "open")
    evidence = FakeEvidence()
    memory = FakeMemory()
    conductor = FakeConductor()

    result = run_cortex_acceptance(
        [event],
        comparison_keys=["declared_state"],
        evidence_ingest=evidence.ingest,
        stage_work_order=conductor.stage,
        memory_ingest=memory.on_sensory_event,
    )

    assert result.memory_results == ()
    assert memory.events == []


def test_memory_opt_in_requires_callback() -> None:
    with pytest.raises(ValueError, match="memory_ingest callback"):
        run_cortex_acceptance(
            [make_event("vision-1", "vision", "open")],
            comparison_keys=["declared_state"],
            evidence_ingest=FakeEvidence().ingest,
            stage_work_order=FakeConductor().stage,
            enable_memory_ingest=True,
        )


def test_envelope_digest_is_distinct_field_from_original_media_digest() -> None:
    event = make_event("audio-1", "audio", "speech")
    evidence = FakeEvidence()
    result = run_cortex_acceptance(
        [event],
        comparison_keys=["declared_state"],
        evidence_ingest=evidence.ingest,
        stage_work_order=FakeConductor().stage,
    )

    assert result.brain_evidence[0].content_sha256 == "a" * 64
    assert result.evidence_receipts[0].sha256 == evidence.receipts[0].sha256
    assert evidence.envelopes[0]["content_sha256"] == "a" * 64
    assert result.evidence_receipts[0].sha256 != "a" * 64


def test_non_created_work_order_is_rejected() -> None:
    event = make_event("vision-1", "vision", "open")
    evidence = FakeEvidence()

    def dispatching_stage(ids: list[str]) -> FakeWorkOrder:
        return FakeWorkOrder(state=State.DISPATCHED, evidence_refs=ids)

    with pytest.raises(RuntimeError, match="CREATED"):
        run_cortex_acceptance(
            [event],
            comparison_keys=["declared_state"],
            evidence_ingest=evidence.ingest,
            stage_work_order=dispatching_stage,
        )


def test_duplicate_event_ids_are_rejected_before_adapter_calls() -> None:
    evidence = FakeEvidence()
    conductor = FakeConductor()
    event = make_event("vision-1", "vision", "open")

    with pytest.raises(ValueError, match="unique"):
        run_cortex_acceptance(
            [event, event],
            comparison_keys=["declared_state"],
            evidence_ingest=evidence.ingest,
            stage_work_order=conductor.stage,
        )

    assert evidence.envelopes == []
    assert conductor.staged == []
