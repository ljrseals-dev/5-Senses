"""Tests for explicit Brain-answer provenance persistence."""
from types import SimpleNamespace

from body_of_secrets.provenance import ProvenanceLedger
from body_of_secrets.provenance.brain import record_provider_answer


class Provider:
    def __init__(self):
        self.artifact_provenance = {
            "backend": "llama.cpp",
            "artifact_sha256": "a" * 64,
            "runtime_loaded_bytes_attested": False,
        }


def test_provider_answer_is_hashed_and_remains_unapproved(tmp_path):
    ledger = ProvenanceLedger(str(tmp_path / "brain.sqlite3"))
    answer = SimpleNamespace(
        question="private question text",
        answer="private generated answer",
        mode="HYBRID",
        truth_status="OFFICIAL",
        provider_declared_truth_status="OFFICIAL",
    )

    record = record_provider_answer(ledger, answer, Provider())

    assert record.event_type == "inference.completed"
    assert record.envelope["details"]["truth_status"] == "UNKNOWN"
    assert record.envelope["details"]["provider_declared_truth_status"] == "OFFICIAL"
    assert record.envelope["lifecycle_state"] == "CANDIDATE"
    assert record.envelope["approval_state"] == "NOT_APPROVED"
    assert record.envelope["provider_provenance"]["artifact_sha256"] == "a" * 64
    stored = ledger._conn.execute(
        "SELECT envelope_json FROM provenance_events"
    ).fetchone()[0]
    assert "private question text" not in stored
    assert "private generated answer" not in stored
    assert ledger.verify()["valid"] is True
    ledger.close()


def test_answer_carried_provider_metadata_takes_precedence(tmp_path):
    ledger = ProvenanceLedger(str(tmp_path / "carried.sqlite3"))
    answer = SimpleNamespace(
        question="q",
        answer="a",
        mode="RESEARCH",
        provider_provenance={"backend": "injected", "artifact_sha256": "b" * 64},
    )

    record = record_provider_answer(ledger, answer, Provider())

    assert record.envelope["provider_provenance"]["backend"] == "injected"
    ledger.close()
