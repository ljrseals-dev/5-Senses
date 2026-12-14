"""Live cross-repository adapter tests for Project Cortex.

The workflow checks out pinned revisions of the Memory Agent and Apple Cider.
No model, sensor, payload, or network inference is exercised by these tests.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from body_of_secrets.cortex.acceptance import run_cortex_acceptance
from body_of_secrets.sensory.events import SensoryEvent


def _load_external_adapters():
    """Load optional cross-repository APIs only in the pinned integration lane."""
    memory_agent = pytest.importorskip("senses_memory.agent").MemoryAgent
    evidence_cortex = pytest.importorskip("evidence.cortex")
    evidence_store = pytest.importorskip("evidence.store")
    conductor = pytest.importorskip("orchestration.conductor")
    orchestration_cortex = pytest.importorskip("orchestration.cortex")
    scope = pytest.importorskip("orchestration.scope")
    work_order = pytest.importorskip("orchestration.work_order")
    return (
        memory_agent,
        evidence_cortex.ingest_cortex_event,
        evidence_store.EvidenceStore,
        conductor.Conductor,
        orchestration_cortex.stage_cortex_work_order,
        scope.Scope,
        work_order.WOState,
    )


def _events() -> list[SensoryEvent]:
    return [
        SensoryEvent(
            event_id="cortex-live-vision-001",
            modality="vision",
            observed_at="2026-12-14T12:00:00Z",
            source="fixture:vision",
            producer="integration-test/vision",
            truth_status="UNKNOWN",
            confidence=0.7,
            content_sha256="a" * 64,
            payload_ref="payloads/not-opened-vision.bin",
            features={"declared_state": "open"},
        ),
        SensoryEvent(
            event_id="cortex-live-audio-001",
            modality="audio",
            observed_at="2026-12-14T12:00:00Z",
            source="fixture:audio",
            producer="integration-test/audio",
            truth_status="UNKNOWN",
            confidence=0.6,
            content_sha256="b" * 64,
            payload_ref="payloads/not-opened-audio.bin",
            features={"declared_state": "closed"},
        ),
    ]


def test_real_memory_and_apple_cider_adapters_are_bound(tmp_path: Path) -> None:
    (MemoryAgent, ingest_cortex_event, EvidenceStore, Conductor, stage_cortex_work_order, Scope, WOState) = _load_external_adapters()
    memory = MemoryAgent(db_path=str(tmp_path / "memory.sqlite"))
    evidence = EvidenceStore(str(tmp_path / "evidence.sqlite"))
    scope = Scope(allowed_specialists={"report_writer"})
    conductor = Conductor(evidence, scope)

    result = run_cortex_acceptance(
        _events(),
        comparison_keys=("declared_state",),
        memory_ingest=memory.on_sensory_event,
        enable_memory_ingest=True,
        evidence_ingest=lambda event: ingest_cortex_event(
            evidence,
            event,
            evidence_payload_ref=f"cortex-events/{event['event_id']}.json",
        ),
        stage_work_order=lambda evidence_ids: stage_cortex_work_order(
            conductor,
            "report_writer",
            evidence_ids,
        ),
    )

    assert len(result.brain_evidence) == 2
    assert len(result.alignment.associations) == 1
    assert len(result.conflict_report.disagreements) == 1

    disagreement = result.conflict_report.disagreements[0]
    assert disagreement.status == "UNRESOLVED"
    assert disagreement.truth_status == "UNKNOWN"
    assert disagreement.confidence is None

    # Actual MemoryAgent persisted the opt-in event atoms.
    stored = {atom.atom_id: atom for atom in memory.store.all_atoms()}
    assert set(stored) == {
        "cortex:cortex-live-vision-001",
        "cortex:cortex-live-audio-001",
    }
    for atom in stored.values():
        assert atom.provenance["truth_status"] == "UNKNOWN"
        assert atom.provenance["content_sha256"] in {"a" * 64, "b" * 64}
        assert atom.metadata["payload_not_loaded"] is True

    # Actual Apple Cider EvidenceStore stores event envelopes, not media bytes.
    manifest = evidence.manifest()
    assert len(manifest) == 2
    for receipt in result.evidence_receipts:
        record = manifest[receipt.evidence_id]
        assert record["artifact_type"] == "cortex.sensory-event/v1"
        assert record["sha256"] == receipt.sha256
        assert record["sha256"] not in {"a" * 64, "b" * 64}

    # Actual Apple Cider staging returns CREATED and does not dispatch.
    work_order = result.work_order
    assert work_order.state is WOState.CREATED
    assert work_order.evidence_refs == [
        receipt.evidence_id for receipt in result.evidence_receipts
    ]
    assert conductor.work_orders[work_order.wo_id].state is WOState.CREATED

    memory.store._conn.close()
    evidence.conn.close()


def test_real_memory_adapter_remains_inactive_without_explicit_opt_in(
    tmp_path: Path,
) -> None:
    (MemoryAgent, ingest_cortex_event, EvidenceStore, Conductor, stage_cortex_work_order, Scope, WOState) = _load_external_adapters()
    memory = MemoryAgent(db_path=str(tmp_path / "memory-opt-out.sqlite"))
    evidence = EvidenceStore(str(tmp_path / "evidence-opt-out.sqlite"))
    conductor = Conductor(evidence, Scope(allowed_specialists={"report_writer"}))

    run_cortex_acceptance(
        [_events()[0]],
        comparison_keys=("declared_state",),
        memory_ingest=memory.on_sensory_event,
        enable_memory_ingest=False,
        evidence_ingest=lambda event: ingest_cortex_event(
            evidence,
            event,
            evidence_payload_ref=f"cortex-events/{event['event_id']}.json",
        ),
        stage_work_order=lambda evidence_ids: stage_cortex_work_order(
            conductor,
            "report_writer",
            evidence_ids,
        ),
    )

    assert memory.store.all_atoms() == []
    assert len(evidence.manifest()) == 1
    assert len(conductor.work_orders) == 1
    assert next(iter(conductor.work_orders.values())).state is WOState.CREATED

    memory.store._conn.close()
    evidence.conn.close()
