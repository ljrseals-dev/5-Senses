"""Tests for the append-only SQLite provenance ledger."""
from __future__ import annotations

import sqlite3

import pytest

from body_of_secrets.provenance import LedgerIntegrityError, ProvenanceLedger


def _event(event_id: str = "event-1") -> dict:
    return {
        "event_id": event_id,
        "event_type": "inference.completed",
        "actor": "brain",
        "details": {"mode": "HYBRID", "question_id": "q-1"},
        "provider_provenance": {
            "backend": "llama.cpp",
            "artifact_sha256": "a" * 64,
        },
        "evidence_refs": ["evidence-1"],
        "lifecycle_state": "CANDIDATE",
        "approval_state": "NOT_APPROVED",
    }


def test_ledger_appends_verifies_and_reopens(tmp_path):
    path = tmp_path / "provenance.sqlite3"
    ledger = ProvenanceLedger(str(path))
    first = ledger.append(_event("event-1"))
    second = ledger.append(_event("event-2"))

    assert first.sequence == 1
    assert second.sequence == 2
    assert first.previous_hash == "0" * 64
    assert second.previous_hash == first.record_hash
    assert ledger.verify()["record_count"] == 2
    ledger.close()

    reopened = ProvenanceLedger(str(path))
    result = reopened.verify()
    assert result["valid"] is True
    assert result["head_sequence"] == 2
    assert [record.event_id for record in reopened.records()] == ["event-1", "event-2"]
    reopened.close()


def test_ledger_redacts_sensitive_keys_before_hashing_and_storage(tmp_path):
    ledger = ProvenanceLedger(str(tmp_path / "redaction.sqlite3"))
    event = _event()
    event["details"] = {
        "api_key": "do-not-store-this",
        "nested": {"password": "also-do-not-store", "safe_label": "kept"},
    }
    record = ledger.append(event)

    assert record.envelope["details"]["api_key"] == "[REDACTED]"
    assert record.envelope["details"]["nested"]["password"] == "[REDACTED]"
    assert record.envelope["details"]["nested"]["safe_label"] == "kept"
    stored = ledger._conn.execute(
        "SELECT envelope_json FROM provenance_events"
    ).fetchone()[0]
    assert "do-not-store-this" not in stored
    assert "also-do-not-store" not in stored
    assert ledger.verify()["valid"] is True
    ledger.close()


def test_ledger_rejects_duplicate_event_ids(tmp_path):
    ledger = ProvenanceLedger(str(tmp_path / "duplicates.sqlite3"))
    ledger.append(_event("duplicate"))
    with pytest.raises(ValueError, match="uniqueness"):
        ledger.append(_event("duplicate"))
    assert ledger.verify()["record_count"] == 1
    ledger.close()


@pytest.mark.parametrize(
    "event, message",
    [
        ({"event_type": "x"}, "actor"),
        ({"event_type": "x", "actor": "brain", "unknown": True}, "unknown"),
        (
            {
                "event_type": "x",
                "actor": "brain",
                "config_sha256": "not-a-digest",
            },
            "config_sha256",
        ),
        (
            {
                "event_type": "x",
                "actor": "brain",
                "evidence_refs": ["same", "same"],
            },
            "duplicates",
        ),
        (
            {
                "event_type": "x",
                "actor": "brain",
                "details": {"score": float("nan")},
            },
            "non-finite",
        ),
        (
            {
                "event_type": "x",
                "actor": "brain",
                "lifecycle_state": True,
            },
            "lifecycle_state",
        ),
        (
            {
                "event_id": "",
                "event_type": "x",
                "actor": "brain",
            },
            "event_id",
        ),
    ],
)
def test_ledger_rejects_invalid_event_envelopes(tmp_path, event, message):
    ledger = ProvenanceLedger(str(tmp_path / "invalid.sqlite3"))
    with pytest.raises(ValueError, match=message):
        ledger.append(event)
    assert ledger.verify()["record_count"] == 0
    ledger.close()


def test_ledger_detects_modified_record_on_startup(tmp_path):
    path = tmp_path / "tampered.sqlite3"
    ledger = ProvenanceLedger(str(path))
    ledger.append(_event())
    ledger.close()

    connection = sqlite3.connect(path)
    connection.execute("DROP TRIGGER provenance_events_no_update")
    row = connection.execute(
        "SELECT envelope_json FROM provenance_events WHERE sequence = 1"
    ).fetchone()
    connection.execute(
        "UPDATE provenance_events SET envelope_json = ? WHERE sequence = 1",
        (row[0].replace('"HYBRID"', '"ALTERED"'),),
    )
    connection.commit()
    connection.close()

    with pytest.raises(LedgerIntegrityError, match="digest mismatch|canonical"):
        ProvenanceLedger(str(path))


def test_ledger_detects_tail_truncation_against_persisted_head(tmp_path):
    path = tmp_path / "truncated.sqlite3"
    ledger = ProvenanceLedger(str(path))
    ledger.append(_event("event-1"))
    ledger.append(_event("event-2"))
    ledger.close()

    connection = sqlite3.connect(path)
    connection.execute("DROP TRIGGER provenance_events_no_delete")
    connection.execute("DELETE FROM provenance_events WHERE sequence = 2")
    connection.commit()
    connection.close()

    with pytest.raises(LedgerIntegrityError, match="head sequence"):
        ProvenanceLedger(str(path))
