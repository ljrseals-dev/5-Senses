# Provider truth-status boundary

## Rule

A provider response is generated candidate content. It cannot establish its own
epistemic status, even when it includes a syntactically valid
`TRUTH_STATUS: OFFICIAL` line or inline tags such as `[OFFICIAL]`.

For every provider-backed answer:

- `Answer.truth_status` remains `UNKNOWN`.
- A recognized provider-declared label is retained separately in
  `Answer.provider_declared_truth_status` for audit and display policy.
- The status line is removed from the user-facing answer text.
- Parsed inline tag markers remain in the legacy `Answer.evidence` field as
  generated-output metadata only; they are not independent source evidence.
- No generated label can promote an answer to OFFICIAL, CONSENSUS, PLAUSIBLE,
  or SPECULATIVE.

The existing expert-rule path is separate: its authored rule output retains its
existing handling. Archive-only answers remain UNKNOWN unless a separate,
provenance-aware evidence evaluation is implemented.

## What can establish a stronger epistemic status?

A future evidence evaluator must receive separately identified,
provenance-bearing source records, validate their identity and integrity, and
apply a reviewed policy that considers source quality, independence, conflicts,
and scope. Provider output may propose claims or candidate labels, but it
cannot validate them.

A SHA-256 match establishes byte identity relative to a trusted expected hash;
it does not establish source authority, truth, license, or model quality.

## Regression coverage

`tests/test_engine.py` verifies that provider output cannot self-promote using
any recognized status line, and that inline tags without a status line also
leave the system status UNKNOWN. The provider's declared label remains
available as separate metadata.

This boundary does not claim that all source-evidence evaluation is complete.

Provider-backed answers also carry a copy of an adapter's optional
`artifact_provenance` mapping in `Answer.provider_provenance`. This allows a
verified local provider to associate model/artifact identity and the weight
SHA-256 with the answer object. It is in-memory answer metadata, not a durable
append-only provenance ledger; persistence and restart verification remain a
separate milestone.
