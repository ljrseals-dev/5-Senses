# Durable provenance ledger

## Scope

`ProvenanceLedger` is a local SQLite append-only event ledger for provenance
records, including provider/model artifact identity, configuration digests,
evidence references, and lifecycle/approval metadata.

It is separate from the existing Memory and Archive stores. It does not replace
them, automatically write every answer, or decide whether an event is true or
approved.

## Record contract

Each append produces a canonical `provenance.event.v1` envelope with:

- monotonically increasing sequence;
- unique event ID and UTC timestamp;
- event type and actor;
- redacted details and provider provenance;
- optional configuration SHA-256;
- evidence references;
- optional lifecycle and approval state;
- previous-record hash.

The record hash is SHA-256 over deterministic UTF-8 JSON with sorted keys,
compact separators, and non-finite numbers rejected. The database stores both
the canonical envelope and its digest.

## Integrity behavior

- SQLite writes use `BEGIN IMMEDIATE` and update the record and head metadata
  in one transaction.
- Startup verifies the complete chain before the ledger accepts appends.
- Sequence gaps, reordered records, altered event content, changed previous
  hashes, digest mismatches, and a truncated event tail relative to the stored
  head are rejected.
- SQLite triggers reject ordinary UPDATE and DELETE statements against event
  rows.
- Duplicate event IDs are rejected.
- Sensitive-key values (API keys, passwords, secrets, tokens, credentials,
  authorization fields, and private-key fields) are redacted before canonical
  serialization and hashing.

## Trust and durability limits

This is tamper-evident local storage, not immutable storage.

The persisted head detects ordinary row modification or tail deletion when the
head metadata remains intact. An attacker who can replace or roll back the
entire SQLite database, including its head metadata, can restore an older
internally consistent ledger. External signed checkpoints or anchoring are
required to detect whole-database rollback.

SQLite triggers are defense-in-depth for normal application use; a process with
direct database-file control can alter the schema. The hash chain is verified
on startup and before every append.

Sensitive-key redaction cannot reliably identify secrets embedded in arbitrary
free-text values. Callers must avoid placing credentials or raw secrets in
unstructured details. The ledger performs no network calls and does not
dereference evidence references.

## Usage

```python
from body_of_secrets.provenance import ProvenanceLedger

ledger = ProvenanceLedger("/var/lib/body-of-secrets/provenance.sqlite3")
record = ledger.append(
    {
        "event_type": "inference.completed",
        "actor": "brain",
        "provider_provenance": {
            "backend": "llama.cpp",
            "model_id": "publisher/model",
            "artifact_id": "model-q4km",
            "artifact_sha256": "<trusted-model-weight-sha256>",
        },
        "evidence_refs": ["ev-123"],
        "lifecycle_state": "CANDIDATE",
        "approval_state": "NOT_APPROVED",
    }
)
ledger.verify()
ledger.close()
```

Callers explicitly decide when an event is written. No automatic memory
promotion, model approval, host action, or dispatch is performed.

## Validation

`tests/test_provenance_ledger.py` covers append/reopen, hash-chain continuity,
sensitive-key redaction, duplicate IDs, invalid envelope rejection, record
tampering, and tail truncation. Tests use temporary SQLite databases and no
external services.
