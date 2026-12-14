# Brain answer provenance bridge

The `record_provider_answer(ledger, answer, provider)` function is an explicit
persistence boundary for provider-backed Brain answers.

- The caller must invoke it; Engine inference does not automatically write.
- Question and answer text are represented only by SHA-256 digests. Raw prompt
  and completion text are not copied to the ledger.
- Provider artifact metadata is copied from `answer.provider_provenance` when
  available, otherwise from `provider.artifact_provenance`.
- Provider-backed output is recorded as `UNKNOWN`, `CANDIDATE`, and
  `NOT_APPROVED`, even if a generated status label claims otherwise.
- Provider-declared status is retained separately for audit.
- No Memory/Archive write, source-evidence evaluation, model approval, host
  operation, or dispatch is performed.
- The ledger's own hash-chain and rollback limitations remain unchanged.

This is a stacked change based on the durable-ledger PR branch
`security/durable-provenance-ledger`. It must not be merged independently of
that ledger implementation.
