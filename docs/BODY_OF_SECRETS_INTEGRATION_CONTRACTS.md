# BODY OF SECRETS — Integration Inventory and Architecture Contracts

**Author:** Lewis James Seals Jr.  
**Organization:** LEWIS Seals Publishing L3C  
**Repository organization:** ljrseals-dev  
**Status:** M1 reconnaissance captured; M2 contracts proposed for review. This document is not evidence that the proposed interfaces are implemented.

## 1. Purpose and authority

This document records the inspected repository baseline and proposes versioned boundaries for integrating 5-Senses, StackAlign, DualBrain, and genius-brain. It preserves each project's existing research and ownership.

The 5-Senses repository remains the cognitive integration home. StackAlign remains an independent host-safety boundary. DualBrain expresses the separation between control and learning. genius-brain remains advisory. No component receives authority merely because it can generate a valid response.

**No implementation is authorized by this document alone.** Review and accept the contracts before feature implementation. No model download, host mutation, remote execution, or automatic memory promotion is introduced here.

## 2. M1 repository inventory

Snapshot date: 2026-12-14. All four requested repositories were located and readable through the connected GitHub repository integration. All report `main` as their default branch.

| Repository | Default branch | Observed main HEAD |
|---|---|---|
| `ljrseals-dev/5-Senses` | `main` | `e2310cffcdaa5bc9556fc694a02c1570f35d12c2` |
| `ljrseals-dev/StackAlign` | `main` | `31e8f5c4b63576dec3c5c0454bfa9fb71f8a8ddf` |
| `ljrseals-dev/DualBrain` | `main` | `3527b68b92fae29bc81bb370918edd17e1206c9e` |
| `ljrseals-dev/genius-brain` | `main` | `a2858ed327388dce442ff6757c3f58f819321fd9` |

The recursive Git trees were readable and not marked truncated: 149 entries in 5-Senses, 339 in StackAlign, 18 in DualBrain, and 44 in genius-brain. These are tree-entry counts, including directories, not source-file counts.

### 2.1 5-Senses

Observed source areas include:

- `body_of_secrets/brain/`: Brain engine, evidence extraction, truth-status handling, provider interfaces, offline C++ provider, sensory evidence adapter.
- `body_of_secrets/memory/store.py`: persistent SQLite key/value memory with source and tags.
- `body_of_secrets/archive/store.py`: SQLite document archive, provenance fields, custom BM25 term statistics and document-term tables.
- `body_of_secrets/neural/hopfield.py` and `body_of_secrets/music/hopfield.py`: Hopfield-related implementations.
- `body_of_secrets/expert/`, `language/`, `sensory/`, `cortex/`, `compression/`, `scouting/`, and `security/`.
- Tests cover memory, archive, expert rules, language, neural models, provider boundaries, sensory events, temporal alignment, conflict reporting, and the offline Cortex acceptance harness.

Observed design: classical-first, local-first, optional provider integration. The existing key/value memory does not currently implement the requested five-state lifecycle or FTS5. The Archive uses custom BM25 tables, not FTS5. Do not replace either store as a shortcut; introduce a compatible, versioned record layer and migrate only through an explicit reviewed migration.

The existing truth vocabulary includes `OFFICIAL`, `CONSENSUS`, `PLAUSIBLE`, `SPECULATIVE`, and `UNKNOWN`. It is not the requested lifecycle vocabulary. These are different concepts and must not be conflated: truth/epistemic classification describes evidence strength; lifecycle state describes review and authorization.

The provider protocol currently centers on `complete(system, user) -> str`. A first-party `OfflineCppProvider` uses a custom native ABI and explicit local library/model paths. The experimental llama.ttf adapter is a bridge contract, not a bundled HarfBuzz/WASM runtime. Neither fact proves llama.cpp or GGUF support.

### 2.2 StackAlign

Observed source areas include Bash CLI and modules, DNF/package controls, EL-family operational documentation, backup/database/hosting/TLS/egress code, a read-only Python audit harness with an experimental C++ target, and an optional agent client.

The StackAlign README describes an experimental beta and explicitly distinguishes plan/read-only behavior from gated operations. The current `lib/agent.sh` client displays model recommendations and does not execute the model's response. The Pinecone Neural integration document records why an unsafe upstream execution path was gated.

A separate open StackAlign PR #83 contains an Ollama/local-model planner and targets `feat/local-state-task-engine`, not `main`. Its own PR description says its latest revision has no workflow run or combined status. It is not a verified mainline integration.

**Mainline CI is not green at this snapshot.** Workflow run `48274668968` reported:
- Ubuntu: `make lint` failed on ShellCheck warnings SC2034 in `lib/selfupdate.sh` and SC2215 in `tests/test_selfupdate.sh`; later steps were skipped.
- AlmaLinux 9 and CentOS Stream 9: fixture-test steps failed.
- Audit-harness Python, golden-comparison, and C++ build jobs passed.

The StackAlign main HEAD has no successful complete CI evidence in this snapshot. Do not merge or base consequential integration changes on an assumed green state. Re-run checks on the current branch after the relevant failures are repaired.

### 2.3 DualBrain

Observed files include `brains.py`, `policy.py`, `sandbox.py`, `memory.py`, `securellm.py`, `gates.py`, and pipeline/engine modules, with two test files.

The current Brain-C class provides plan/revision methods; Brain-L calls a backend. `LocalPolicy` records human-approval and network policy, and a signed-directive prototype exists. The current hierarchical memory is in-memory. The sandbox is a resource-limited subprocess reference implementation; its own documentation says to replace it with a real microVM driver for production. It is not equivalent to StackAlign or a security boundary for privileged host actions. The AES-GCM weight vault provides encryption-at-rest functionality but is not an independently trusted artifact manifest or model compatibility validator.

No open PRs were returned for DualBrain in the inspected search.

### 2.4 genius-brain

Observed source includes pure routing/domain models, model and memory ports, stub providers, sensitivity-map code, escalation/orchestration, hashing/redaction, and both in-memory and JSONL provenance adapters.

The router is explicitly advisory. The sensitivity map stores paired LOW/MAX scores and defaults to a minimum of three pairs, but snapshot validation, held-out evaluation, calibration, and strict numeric typing need strengthening. In Python, booleans are integers; validators must explicitly reject booleans for numeric fields.

The ledger canonicalizes and hash-chains records and redacts selected values. The current ledger constructor loads existing records and trusts the last record's hash as its head without first verifying the full chain. The JSONL adapter appends lines but does not itself provide a transactional append protocol, fsync durability, interrupted-write recovery, or multi-writer serialization. A hash chain is tamper-evident, not immutable.

No open PRs were returned for genius-brain in the inspected search.

## 3. Integration dependency map

```text
                         HUMAN OPERATOR
                               |
                         approval decision
                               v
5-SENSES Brain-L ---> typed proposal ---> Brain-C policy authority
     |                    |                       |
     |                    |                       v
     |                    |               approval capability
     |                    |                       |
     v                    v                       v
Memory / Archive     genius-brain advice      StackAlign boundary
Classical reasoning  LOW / HIGH / MAX         inspect -> plan
Local provider       sensitivity estimate      validate -> approve
Evidence / truth     advisory provenance       apply -> verify
     |                    |                       |
     +------ provenance and evidence references--+
                              |
                      durable audit record
```

Trust direction is intentionally asymmetric:
- Brain-L may observe, retrieve, reason, and propose.
- genius-brain may recommend a reasoning gear and record its advice.
- Brain-C evaluates policy and records authorization.
- StackAlign independently validates the approved typed operation and its host preconditions.
- A model response, a hash match, a successful parse, or a router recommendation is never authorization.

## 4. M2 proposed contracts

All contracts below require explicit versioning. Unknown major versions fail closed. Unknown fields are rejected unless an individual schema explicitly declares an extension map.

### 4.1 Knowledge lifecycle

Canonical lifecycle values:

- `OBSERVED`: captured input with source metadata; not yet a knowledge candidate.
- `CANDIDATE`: selected for review or reasoning; may be model-generated.
- `VALIDATED`: supported by independent evidence and an authorized validation procedure.
- `REJECTED`: reviewed and rejected; retained only under the applicable retention policy.
- `APPROVED`: explicitly approved for a named use by an authorized human or policy authority.

Allowed transitions:
- OBSERVED -> CANDIDATE or REJECTED
- CANDIDATE -> VALIDATED or REJECTED
- VALIDATED -> APPROVED or REJECTED
- APPROVED -> REJECTED (revocation)
- REJECTED is terminal; a corrected observation is a new record linked to the rejected record.

No automatic transition is allowed from generated output to VALIDATED or APPROVED. The actor, reason, timestamp, evidence references, and previous state must be recorded for every transition. Approval is purpose-scoped and does not authorize host execution.

The existing epistemic labels (OFFICIAL / CONSENSUS / PLAUSIBLE / SPECULATIVE / UNKNOWN) remain a separate evidence-classification field. They do not replace lifecycle state.

### 4.2 Memory record envelope

Proposed `memory.record.v1` required fields:
- `schema_version`: exact string `memory.record.v1`.
- `record_id`: stable non-empty identifier.
- `memory_tier`: `working`, `episodic`, `semantic`, `associative`, or `archive`.
- `content`: typed payload or canonical text representation.
- `source`: source kind and stable source reference; no credentials.
- `created_at`: UTC RFC 3339 timestamp.
- `content_sha256`: lowercase 64-character SHA-256 of canonical content bytes.
- `lifecycle_state`: one of the five lifecycle values above.
- `epistemic_status`: existing evidence classification, if applicable.
- `processing_history`: ordered references to transformations and model/provider identifiers.
- `revision`: positive integer.

Optional fields include tags, temporal links, supersedes/superseded_by, and external evidence references. Updates create a new revision; they do not silently overwrite historical provenance. Deletion is an explicit audited operation with a tombstone and retention semantics. Persisted records must be tested across process restarts.

Do not store every memory tier in one untyped blob. Existing Memory and Archive remain supported adapters until a reviewed migration is implemented.

### 4.3 Provider-neutral inference boundary

Proposed provider contract operations:
- `provider_info() -> ProviderInfo`
- `inspect_model(ModelSpec) -> ModelInspection`
- `load_model(ModelSpec, RuntimeConfig) -> LoadReport`
- `infer(InferenceRequest) -> InferenceResult`
- `resource_report() -> ResourceReport`
- `shutdown() -> ShutdownReport`

`ModelSpec` identifies an explicit local artifact path, format, expected digest, provider compatibility, and optional tokenizer/adapter manifests. It does not accept a remote model ID as an implicit download instruction.

`RuntimeConfig` carries explicit context length, thread count, batch size, timeout, memory ceilings, and requested device. `LoadReport` must distinguish provider initialized from model loaded. `InferenceResult` must identify provider, model digest, actual device/backend, context allocation, token counts, duration, and response status. A failure is typed and cannot be converted into an apparently successful empty answer.

Default mode is offline. Missing model files fail with an actionable error. No fallback to a remote API, another model, or a different quantization is permitted without an explicit operator choice. CPU is the baseline; GPU acceleration is reported only when the runtime confirms the active backend.

Provider adapters are isolated from memory and reasoning. The initial genuine GGUF path should be llama.cpp after inspection of a pinned upstream revision and its actual ABI/build options. The existing custom offline C++ ABI remains a separate provider until format compatibility is demonstrated. Safetensors is a distinct artifact format and must not be treated as GGUF.

### 4.4 Model artifact manifest and trust

Proposed `model.manifest.v1` includes model ID/version, source, exact filename, byte size, format, quantization, tokenizer identity, license metadata, expected SHA-256, signature/key identity, and verification time.

The expected digest and signing trust anchor must be provisioned independently of the model download source. A manifest downloaded alongside an artifact from the same untrusted endpoint is not independent trust. Signature verification uses a pinned public-key fingerprint or another explicitly provisioned trust anchor. Hashing uses bounded streaming/chunked reads.

Artifact policy:
- GGUF and safetensors are preferred where compatible.
- Pickle-capable formats and arbitrary serialized objects are untrusted.
- `.pt`, `.pth`, and `.bin` are inspected individually; extensions do not establish safety.
- Never import model-supplied Python code or deserialize with unsafe pickle settings merely to inspect weights.
- A digest mismatch, invalid signature, size mismatch, unsupported format, incompatible tokenizer, or adapter/base mismatch rejects the artifact.

A valid digest proves byte equality to the trusted expected digest; it does not prove the model is benign, licensed, accurate, or safe to execute.

### 4.5 Strict JSON configuration and snapshots

Every persisted JSON object has a named schema and version. Validation rejects missing required fields, unknown fields, duplicate keys, booleans in numeric slots, non-finite numbers, out-of-range values, malformed hashes, inconsistent dimensions, and unsupported versions. JSON parsers must reject NaN/Infinity constants and duplicate object keys. Invalid configuration is rejected, never silently repaired.

Configuration snapshots include schema version, canonicalization identifier, content digest, source model/provider identity, and creation metadata. A snapshot hash is not a signature and does not make the snapshot trusted. Migrations are explicit, version-to-version, tested transformations.

Strict action proposal parsing is separate from authorization. A parsed action is only a candidate; it must pass Brain-C and StackAlign validation.

### 4.6 Advisory routing

Proposed `routing.observation.v1` requires task class, declared risk class, selected gear, evaluator identity, score, budget context, model/provider revision, and dataset partition. Pair IDs bind comparable LOW/HIGH/MAX trials.

Training and held-out evaluation are separate immutable partitions. A pair may not cross partitions. The evaluator cannot be the same unreviewed model prediction being evaluated. Minimum sample counts are configurable and versioned. Snapshot schemas reject booleans, NaN, infinity, out-of-range scores, duplicate pair IDs, unbalanced pairs, and unknown feature keys.

Routing output includes recommendation, rationale, observation count, map version, confidence/calibration status, and budget risk. Until held-out results support the map, the recommendation is marked uncalibrated and cannot override Brain-C. No accuracy guarantee is implied by LOW/HIGH/MAX.

### 4.7 Durable provenance ledger

Proposed `provenance.event.v1` includes event/session IDs, UTC timestamp, event type, provider/model ID and digest where applicable, configuration digest, source/evidence references, lifecycle and approval state, redaction status, previous-record digest, and current-record digest.

Canonical serialization must be deterministic and versioned. Secret redaction occurs before persistence and before hashing. Do not persist API keys, passwords, private tokens, database credentials, or sensitive host data.

The store must verify the complete chain on startup before accepting appends. It must detect altered, missing, reordered, duplicate, and truncated records. Writes require a defined transaction and recovery protocol. A SQLite append-only table with transaction boundaries is the preferred first durable adapter; JSONL remains a portable export/interchange format. Multi-process writer coordination must be explicit. External anchoring or signed checkpoints are required if rollback of the entire ledger by an attacker is in scope.

A hash chain is tamper-evident only relative to a trusted prior head; it is not immutable storage.

### 4.8 Brain-C and StackAlign action boundary

Proposed `stackalign.plan.v1` contains a plan ID, operation enum, typed parameters, target host profile, precondition set, expected effects, rollback plan reference, expiry, and content digest. It does not contain an arbitrary shell command or free-form script.

Brain-C approval is a separate `approval.capability.v1` bound to the exact plan digest, operation, target, expiry, one-time nonce, approving principal, and policy version. StackAlign independently validates the capability, policy, host state, and rollback prerequisites before apply. A capability cannot be reused for a changed plan or another host.

The sequence is discover -> inspect -> plan -> validate -> request approval -> apply only if explicitly authorized -> verify -> record -> rollback if required. The default is plan-only. A model cannot mint an approval capability. StackAlign does not share an unrestricted shell, database, or credential store with 5-Senses.

Target platform policy remains AlmaLinux/Rocky Linux 9 and 10 where supported, DNF-first, Bash-oriented, with no Ubuntu deployment assumptions.

## 5. Implementation order after contract review

1. M1: inventory and evidence baseline — captured in this document; detailed PR and CI inventories remain to be reconciled.
2. M2: review and accept provider, memory, artifact, JSON, routing, ledger, and StackAlign contracts.
3. M3: implement and test the actual local runtime adapter and independently trusted artifact verification.
4. M4: strict JSON schemas, snapshots, and compatibility validation.
5. M5: connect inference to existing classical reasoning and memory without replacing them.
6. M6: harden advisory routing and durable provenance; held-out evaluation required.
7. M7: typed StackAlign plan/approval interface; no direct model execution.
8. M8: offline acceptance, platform-specific verification, security review, and release report.

## 6. Verification status and limitations

- Repository discovery and recursive source-tree inventory: performed through GitHub read operations.
- Source review: focused files listed above were read; this is not a complete line-by-line audit of every source file.
- 5-Senses main CI: workflow runs `49233411031` and `49233411034` reported success for the observed HEAD.
- StackAlign main CI: workflow run `48274668968` reported failure as described above.
- DualBrain main CI: no workflow runs returned for the observed HEAD.
- genius-brain main CI: no workflow runs returned for the observed HEAD.
- Local execution of `make lint`, `make test`, Python tests, native builds, or hardware inference: NOT RUN in this connector-only inspection.
- Real llama.cpp/GGUF inference, GPU inference, KTransformers/SGLang benchmarks, signed model-manifest verification, restart-recovery tests, and end-to-end offline StackAlign approval: NOT RUN.

This inventory is a point-in-time record. Recheck default branches, HEAD SHAs, PRs, and CI before every implementation branch and before release.
