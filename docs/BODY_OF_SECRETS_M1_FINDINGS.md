# BODY OF SECRETS — M1 Detailed Findings and Implementation Blockers

**Snapshot:** 2026-12-14  
**Scope:** Focused source review of the four repositories named in BODY OF SECRETS.  
**Status:** Findings are source observations, not a complete security audit. No source code is changed by this report.

## 1. 5-Senses — epistemic status must not be self-asserted

### Finding: model output can declare its own truth status

Files:
- `body_of_secrets/brain/engine.py`
- `body_of_secrets/brain/truth_status.py`
- `body_of_secrets/brain/evidence.py`

The Brain engine calls `reconcile(raw)` on provider output. `reconcile` accepts a syntactically valid `TRUTH_STATUS:` line from that same output before considering the tag census. Therefore, a provider can emit `TRUTH_STATUS: OFFICIAL` and the returned `Answer.truth_status` can reflect that declaration without independent source validation.

This violates the BODY OF SECRETS rule that generated output cannot validate itself. It is not enough to change the prompt. The response contract must classify provider output as a candidate by default; epistemic status must be computed only from separately identified, provenance-bearing evidence and a reviewed validation procedure. Any human approval must be a separate lifecycle transition and audit event.

**Disposition:** Critical M5 blocker. Add regression tests for self-declared OFFICIAL/CONSENSUS/PLAUSIBLE/UNKNOWN values before changing behavior. Preserve the existing epistemic vocabulary, but prevent model self-promotion.

## 2. 5-Senses — memory and archive semantics

Files:
- `body_of_secrets/memory/store.py`
- `body_of_secrets/archive/store.py`
- `body_of_secrets/neural/hopfield.py`

Observed:
- The Memory store persists key/value JSON in SQLite with source and tags, but no lifecycle state, record digest, processing history, revision chain, or FTS5 index.
- The Archive uses custom `term_stats` and `doc_terms` tables for BM25. It is SQLite-backed, but it is not an FTS5 implementation.
- The Hopfield implementation uses global `random.shuffle` in asynchronous recall. It does not expose a per-network RNG/seed parameter, making deterministic recall tests and reproducible evaluation harder.

**Disposition:** Preserve current APIs and databases. Add a new versioned evidence/lifecycle layer, migration plan, and deterministic RNG injection. Do not rename custom BM25 as FTS5.

## 3. 5-Senses — local provider claims

Files:
- `body_of_secrets/brain/providers.py`
- `body_of_secrets/brain/offline_cpp_provider.py`
- `docs/LLAMA-TTF-BRAIN.md`
- `docs/LLAMA-TTF-BRIDGE-SPEC.md`

Observed:
- The generic provider protocol is only `complete(system, user) -> str`; it does not expose provider/model identity, inspect/load state, resource reports, actual device, explicit shutdown, or structured timeout/failure metadata.
- The first-party native provider uses a custom `offline-llm-cpp` C ABI. No evidence in the inspected 5-Senses tree establishes GGUF or llama.cpp compatibility.
- The llama.ttf adapter invokes a separately installed executable. Its documentation explicitly states that this repository does not bundle the HarfBuzz/WASM bridge and that end-to-end inference is unverified.
- The llama.ttf adapter checks output length after `subprocess.run(capture_output=True)` has already buffered stdout. This is not a byte-bounded streaming response limit. It also validates a path before execution rather than using a race-resistant opened file descriptor. Its own design note lists missing process-group cleanup and other unresolved hardening requirements.

**Disposition:** Do not call the bridge a completed local model runtime. Define the provider contract first. Inspect and pin a real llama.cpp build/ABI before implementing GGUF support. Add resource-safe subprocess handling only if the bridge remains in scope.

## 4. 5-Senses — hashes and snapshots are not independent trust

Files:
- `body_of_secrets/scouting/integrity.py`
- `body_of_secrets/music/snapshots.py`
- `body_of_secrets/compression/quantize.py`

Observed:
- Scouting integrity code provides chunked SHA-256 and file-manifest verification, including regular-file and path checks. The inspected manifest format does not itself establish an independently trusted signature/key anchor or prove the manifest arrived through a trusted channel.
- Music snapshots hash their contents and verify against an adjacent metadata manifest. This detects accidental or local content changes relative to that manifest, but does not authenticate who produced the manifest or anchor it independently.
- The quantizer includes useful finite-number and boolean rejection checks for integer parameters; these safeguards should be reused as patterns rather than reimplemented inconsistently.

**Disposition:** Reuse stable-file hashing where appropriate, but add a separate signed artifact manifest and independently provisioned trust anchor. Distinguish integrity, authenticity, license, safety, and model quality claims.

## 5. DualBrain — prototype boundaries are not host security

Files:
- `dualbrain/brains.py`
- `dualbrain/policy.py`
- `dualbrain/sandbox.py`
- `dualbrain/memory.py`
- `dualbrain/securellm.py`

Observed:
- Brain-C currently plans and revises; the reviewed code does not implement a durable independent approval-capability service.
- Brain-L delegates to a callable backend.
- `LocalPolicy` records approval/network policy, but the inspected reference code does not demonstrate a full end-to-end authorization path to StackAlign.
- The sandbox writes caller-provided files and launches a Python subprocess with rlimits and a timeout. It is a prototype, not a VM/container boundary or a host privilege boundary.
- HierarchicalMemory is an in-memory dictionary. It does not survive restart.
- WeightVault encrypts/decrypts bytes with AES-GCM and binds name/hash as AAD; it does not independently verify a model's origin, license, format compatibility, or approved manifest.

**Disposition:** Retain as a reference for authority separation and encrypted storage. Do not grant it host execution. Implement the approval capability at a separately tested policy boundary and let StackAlign validate it independently.

## 6. genius-brain — provenance and sensitivity hardening

Files:
- `genius_brain/app/ledger.py`
- `genius_brain/adapters/jsonl_provenance_store.py`
- `genius_brain/app/sensitivity_map.py`
- `genius_brain/domain/router.py`

Observed:
- `ProvenanceLedger.__init__` reads existing records and trusts the final record's hash as the new head without verifying the full chain at startup.
- The JSONL adapter appends without an explicit transaction, fsync, writer lock, or truncated-final-record recovery protocol.
- The sensitivity map's score validator checks numeric bounds but does not explicitly reject booleans. Python treats booleans as integers, so `True` can satisfy a score range check.
- Snapshot loading coerces values with `int()` and `float()` rather than applying a strict schema first.
- The routing function is deterministic and advisory, but the inspected implementation does not itself establish held-out evaluation or calibrated confidence.

**Disposition:** Critical M6 blocker. Verify the complete chain before append; define durable storage/recovery; add strict versioned schemas; explicitly reject bool, NaN, and infinity; track dataset partitions and held-out evaluation.

## 7. StackAlign — baseline and integration readiness

Files:
- `lib/agent.sh`
- `lib/exec.sh`
- `docs/PINECONE-AGENT-INTEGRATION.md`
- `README.md`

Observed:
- The current agent client is a planning/recommendation interface and does not execute model output.
- The agent sidecar is optional and can communicate with a remote HTTPS endpoint when an explicit environment flag is enabled; this is not a default offline local-model runtime.
- The current main CI run `48274668968` failed. Ubuntu ShellCheck findings are documented in the main integration inventory. AlmaLinux 9 and CentOS Stream 9 fixture-test steps also failed.
- PR #83 contains a constrained Ollama/local model path but is based on `feat/local-state-task-engine`, not main; the PR description reports no current-head workflow run or combined status.

**Disposition:** Repair and revalidate StackAlign mainline first. Reconcile PR #83's branch ancestry and complete CI evidence before considering any cherry-pick or merge. Keep model planning separate from privileged host operations.

## 8. CI and verification baseline

| Repository | Observed CI evidence |
|---|---|
| 5-Senses | Main HEAD runs `49233411031` and `49233411034` succeeded. |
| StackAlign | Main run `48274668968` failed; detailed job results are in the integration inventory. |
| DualBrain | No workflow runs returned for observed HEAD; no workflow directory appeared in the recursive tree. |
| genius-brain | No workflow runs returned for observed HEAD; no workflow directory appeared in the recursive tree. |

Local execution of tests, lint, C++ builds, runtime inference, hardware profiling, and offline acceptance was **NOT RUN** during this connector-based review.

## 9. Required order of remediation

1. Review and accept the M2 interface contracts in `BODY_OF_SECRETS_INTEGRATION_CONTRACTS.md`.
2. Add tests that prevent model self-declared truth promotion.
3. Harden strict JSON and model-manifest trust before loading untrusted artifacts.
4. Complete the provider contract and validate a pinned llama.cpp/GGUF runtime independently.
5. Add deterministic Hopfield evaluation and versioned memory lifecycle records.
6. Harden genius-brain ledger startup verification, durable writes, and sensitivity snapshots.
7. Repair StackAlign main CI before introducing the integration boundary.
8. Only then connect Brain-C approvals to typed StackAlign plans.

No feature should be marked complete until its own test and CI evidence exists. No repository-wide rewrite is warranted by these findings.
