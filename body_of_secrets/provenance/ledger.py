"""Transactional, hash-chained SQLite provenance ledger.

The ledger is tamper-evident relative to its stored head. It is not immutable
storage and cannot detect rollback of the entire database without an external
trusted checkpoint.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


SCHEMA_VERSION = "provenance.event.v1"
_ZERO_HASH = "0" * 64
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SENSITIVE_KEY = re.compile(
    r"(?:api[_-]?key|password|passwd|secret|token|credential|authorization|private[_-]?key)",
    re.IGNORECASE,
)
_ALLOWED_FIELDS = {
    "event_id",
    "created_at",
    "event_type",
    "actor",
    "details",
    "provider_provenance",
    "config_sha256",
    "evidence_refs",
    "lifecycle_state",
    "approval_state",
}


class LedgerIntegrityError(RuntimeError):
    """Raised when the persisted ledger fails chain or head verification."""


@dataclass(frozen=True)
class LedgerRecord:
    sequence: int
    event_id: str
    created_at: str
    event_type: str
    previous_hash: str
    record_hash: str
    envelope: dict[str, Any]


def _reject_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant is not allowed: {value}")


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _validate_json(value: Any, path: str = "event") -> None:
    if value is None or isinstance(value, (str, bool, int)):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"{path} contains a non-finite number")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _validate_json(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{path} object keys must be strings")
            _validate_json(item, f"{path}.{key}")
        return
    raise ValueError(f"{path} contains a non-JSON value")


def _redact(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            key: "[REDACTED]" if _SENSITIVE_KEY.search(key) else _redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact(item) for item in value]
    return value


def _canonical_json(value: Mapping[str, Any]) -> str:
    return json.dumps(
        dict(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def _parse_timestamp(value: Any) -> str:
    if value is None:
        return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    if not isinstance(value, str) or not value.strip():
        raise ValueError("created_at must be a non-empty timezone-aware ISO-8601 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("created_at must be a timezone-aware ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("created_at must include a timezone offset")
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class ProvenanceLedger:
    """Append-only local provenance ledger with startup chain verification."""

    def __init__(self, db_path: str = "provenance.sqlite3") -> None:
        self.db_path = db_path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            db_path,
            timeout=5.0,
            isolation_level=None,
        )
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")
        self._conn.execute("PRAGMA busy_timeout = 5000")
        self._conn.execute("PRAGMA synchronous = FULL")
        self._create_schema()
        try:
            self.verify()
        except Exception:
            self._conn.close()
            raise

    def _create_schema(self) -> None:
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS ledger_meta (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                head_sequence INTEGER NOT NULL,
                head_hash TEXT NOT NULL
            );

            INSERT OR IGNORE INTO ledger_meta
                (singleton, head_sequence, head_hash)
            VALUES (1, 0, '0000000000000000000000000000000000000000000000000000000000000000');

            CREATE TABLE IF NOT EXISTS provenance_events (
                sequence INTEGER PRIMARY KEY,
                event_id TEXT NOT NULL UNIQUE,
                envelope_json TEXT NOT NULL,
                previous_hash TEXT NOT NULL,
                record_hash TEXT NOT NULL UNIQUE
            );

            CREATE TRIGGER IF NOT EXISTS provenance_events_no_update
            BEFORE UPDATE ON provenance_events
            BEGIN
                SELECT RAISE(ABORT, 'provenance events are append-only');
            END;

            CREATE TRIGGER IF NOT EXISTS provenance_events_no_delete
            BEFORE DELETE ON provenance_events
            BEGIN
                SELECT RAISE(ABORT, 'provenance events are append-only');
            END;
            """
        )

    def verify(self) -> dict[str, Any]:
        """Verify every event, sequence, link, digest, and persisted head."""
        with self._lock:
            meta = self._conn.execute(
                "SELECT head_sequence, head_hash FROM ledger_meta WHERE singleton = 1"
            ).fetchone()
            if meta is None:
                raise LedgerIntegrityError("ledger head metadata is missing")

            expected_sequence = 1
            expected_previous = _ZERO_HASH
            rows = self._conn.execute(
                """
                SELECT sequence, event_id, envelope_json, previous_hash, record_hash
                FROM provenance_events ORDER BY sequence ASC
                """
            ).fetchall()

            for row in rows:
                if row["sequence"] != expected_sequence:
                    raise LedgerIntegrityError("ledger sequence gap or reordering detected")
                try:
                    envelope = json.loads(
                        row["envelope_json"],
                        object_pairs_hook=_unique_object,
                        parse_constant=_reject_constant,
                    )
                except (json.JSONDecodeError, ValueError) as exc:
                    raise LedgerIntegrityError("ledger event JSON is invalid") from exc
                if not isinstance(envelope, dict):
                    raise LedgerIntegrityError("ledger event envelope is not an object")
                if envelope.get("schema_version") != SCHEMA_VERSION:
                    raise LedgerIntegrityError("unsupported ledger event schema version")
                if envelope.get("sequence") != expected_sequence:
                    raise LedgerIntegrityError("ledger envelope sequence does not match row")
                if envelope.get("event_id") != row["event_id"]:
                    raise LedgerIntegrityError("ledger event ID does not match row")
                if envelope.get("previous_hash") != expected_previous:
                    raise LedgerIntegrityError("ledger previous-hash link is invalid")
                if row["previous_hash"] != expected_previous:
                    raise LedgerIntegrityError("ledger previous-hash column is invalid")
                try:
                    canonical = _canonical_json(envelope)
                except (TypeError, ValueError) as exc:
                    raise LedgerIntegrityError("ledger event cannot be canonicalized") from exc
                if canonical != row["envelope_json"]:
                    raise LedgerIntegrityError("ledger event serialization is not canonical")
                actual_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                if actual_hash != row["record_hash"]:
                    raise LedgerIntegrityError("ledger event digest mismatch")
                expected_previous = actual_hash
                expected_sequence += 1

            actual_sequence = expected_sequence - 1
            if meta["head_sequence"] != actual_sequence:
                raise LedgerIntegrityError("ledger head sequence does not match stored events")
            if meta["head_hash"] != expected_previous:
                raise LedgerIntegrityError("ledger head hash does not match stored events")

            return {
                "valid": True,
                "record_count": actual_sequence,
                "head_sequence": actual_sequence,
                "head_hash": expected_previous,
            }

    def append(self, event: Mapping[str, Any]) -> LedgerRecord:
        """Append one redacted event atomically and return its content hash."""
        if not isinstance(event, Mapping):
            raise ValueError("event must be a mapping")
        unknown = set(event) - _ALLOWED_FIELDS
        if unknown:
            raise ValueError(f"unknown provenance event fields: {', '.join(sorted(unknown))}")

        event_type = event.get("event_type")
        actor = event.get("actor")
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be a non-empty string")
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("actor must be a non-empty string")

        event_id = event.get("event_id")
        if event_id is None:
            event_id = str(uuid.uuid4())
        if not isinstance(event_id, str) or not event_id.strip():
            raise ValueError("event_id must be a non-empty string")
        created_at = _parse_timestamp(event.get("created_at"))

        details = event.get("details", {})
        provider_provenance = event.get("provider_provenance", {})
        if not isinstance(details, Mapping):
            raise ValueError("details must be an object")
        if not isinstance(provider_provenance, Mapping):
            raise ValueError("provider_provenance must be an object")

        config_sha256 = event.get("config_sha256")
        if config_sha256 is not None and (
            not isinstance(config_sha256, str) or not _SHA256.fullmatch(config_sha256)
        ):
            raise ValueError("config_sha256 must be lowercase SHA-256 hex")

        evidence_refs = event.get("evidence_refs", [])
        if not isinstance(evidence_refs, list) or any(
            not isinstance(item, str) or not item.strip() for item in evidence_refs
        ):
            raise ValueError("evidence_refs must be a list of non-empty strings")
        if len(evidence_refs) != len(set(evidence_refs)):
            raise ValueError("evidence_refs must not contain duplicates")

        for state_field in ("lifecycle_state", "approval_state"):
            state_value = event.get(state_field)
            if state_value is not None and (
                not isinstance(state_value, str) or not state_value.strip()
            ):
                raise ValueError(f"{state_field} must be a non-empty string or null")

        redacted_details = _redact(dict(details))
        redacted_provider = _redact(dict(provider_provenance))
        _validate_json(redacted_details, "details")
        _validate_json(redacted_provider, "provider_provenance")

        with self._lock:
            try:
                self._conn.execute("BEGIN IMMEDIATE")
                self.verify()
                meta = self._conn.execute(
                    "SELECT head_sequence, head_hash FROM ledger_meta WHERE singleton = 1"
                ).fetchone()
                sequence = int(meta["head_sequence"]) + 1
                previous_hash = str(meta["head_hash"])
                envelope = {
                    "schema_version": SCHEMA_VERSION,
                    "sequence": sequence,
                    "event_id": event_id,
                    "created_at": created_at,
                    "event_type": event_type,
                    "actor": actor,
                    "details": redacted_details,
                    "provider_provenance": redacted_provider,
                    "config_sha256": config_sha256,
                    "evidence_refs": list(evidence_refs),
                    "lifecycle_state": event.get("lifecycle_state"),
                    "approval_state": event.get("approval_state"),
                    "previous_hash": previous_hash,
                }
                _validate_json(envelope)
                canonical = _canonical_json(envelope)
                record_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
                self._conn.execute(
                    """
                    INSERT INTO provenance_events
                        (sequence, event_id, envelope_json, previous_hash, record_hash)
                    VALUES (?, ?, ?, ?, ?)
                    """,
                    (sequence, event_id, canonical, previous_hash, record_hash),
                )
                self._conn.execute(
                    """
                    UPDATE ledger_meta
                    SET head_sequence = ?, head_hash = ?
                    WHERE singleton = 1
                    """,
                    (sequence, record_hash),
                )
                self._conn.execute("COMMIT")
            except sqlite3.IntegrityError as exc:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise ValueError("provenance event violates ledger uniqueness constraints") from exc
            except Exception:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise

        return LedgerRecord(
            sequence=sequence,
            event_id=event_id,
            created_at=created_at,
            event_type=event_type,
            previous_hash=previous_hash,
            record_hash=record_hash,
            envelope=envelope,
        )

    def records(self) -> list[LedgerRecord]:
        """Return a verified snapshot of all records in append order."""
        self.verify()
        with self._lock:
            rows = self._conn.execute(
                """
                SELECT sequence, event_id, envelope_json, previous_hash, record_hash
                FROM provenance_events ORDER BY sequence ASC
                """
            ).fetchall()
            result: list[LedgerRecord] = []
            for row in rows:
                envelope = json.loads(row["envelope_json"])
                result.append(
                    LedgerRecord(
                        sequence=row["sequence"],
                        event_id=row["event_id"],
                        created_at=envelope["created_at"],
                        event_type=envelope["event_type"],
                        previous_hash=row["previous_hash"],
                        record_hash=row["record_hash"],
                        envelope=envelope,
                    )
                )
            return result

    def close(self) -> None:
        with self._lock:
            self._conn.close()
