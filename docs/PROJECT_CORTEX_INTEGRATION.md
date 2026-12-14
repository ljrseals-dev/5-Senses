# Project Cortex Integration Contract

**Status:** first integration slice; sensory event schema v1 is implemented in
`body_of_secrets/sensory/events.py`. This document describes intended boundaries,
not completed hardware or model integrations.

## Repository responsibilities

| Repository | Cortex role | Integration boundary |
| --- | --- | --- |
| `5-Senses` | Core Brain, classical reasoning, expert rules, archive, sensory event contract | Owns the canonical event schema and receives normalized observations |
| `5-Senses-LeWM` | Eyes / visual world model | Emits vision observations through a versioned adapter; model output remains model evidence |
| `5-Senses` Ears work | Audio / speech / music | Emits audio observations; microphone access and recording require explicit permission |
| `DualBrain` | Policy and generation orchestration | Consumes approved tasks and returns candidate work; cannot override local policy |
| `hierarchical-memory-agent` | Persistent hierarchical memory | Optional memory adapter; raw atoms remain retrievable |
| `apple-cider` | Conductor, work orders, evidence and independent review gates | Coordinates scoped specialist work; only its review roles may mark work verified |
| `5-Senses--defensive-harness` | Defensive validation | Experimental draft only; no claim of production security certification |
| `Equation-Solver-v2` | Optional downstream math application | Not part of Eyes, Ears, or Brain. Its Show-Your-Work Contract is a precedent for truth-status separation |
| `redesigned-fiesta` (Brute Genius) | Optional bounded discrete search service | Never modify the original repository; any work must follow the user's isolated-fork requirement |

## Sensory event v1

Every adapter should normalize an observation to `SensoryEvent` with:

- stable event identifier and modality;
- timezone-aware ISO-8601 observation time;
- source and producer identifiers;
- truth status from `OFFICIAL | CONSENSUS | PLAUSIBLE | SPECULATIVE | UNKNOWN`;
- optional confidence in the closed interval [0, 1];
- optional SHA-256 digest of the referenced content;
- optional local relative payload reference;
- JSON-compatible extracted features.

The event envelope is metadata, not the media itself. It does not open payload references,
capture devices, download models, or contact remote services. Consumers must independently
validate payload size, format, hash, permissions, and retention policy.

## Evidence and truth rules

1. A model prediction is not automatically a verified fact.
2. A camera/audio observation records what an adapter observed; it does not prove the interpretation.
3. AI-generated narrative, OCR, speech recognition, and inferred scene descriptions remain
   unverified unless checked by an independent method.
4. Preserve source hashes and transformation lineage when content is transformed.
5. The Equation-Solver-v2 Show-Your-Work Contract is a precedent: symbolic transformations
   may be labeled machine-verified only when the symbolic checker actually verifies them.
   A UI ledger that merely checks supplied claims is not an independent proof.
6. Apple Cider's verification gate requires both independent falsification paths to pass;
   Brain modules must not self-promote their own outputs to VERIFIED.

## Safety and privacy boundaries

- Offline-first by default; no telemetry.
- No ambient recording, hidden screen capture, or implicit sensor permission.
- No automatic model downloads or remote fallback.
- No speech-triggered filesystem writes, builds, or command execution.
- Never load pickle-capable checkpoints from untrusted sources.
- Keep generated outputs, raw observations, model predictions, and verified claims distinct.
- Apply explicit resource, storage, retention, and deletion limits.
- Treat every imported file, model, adapter, and specialist response as untrusted input.

## Build sequence

1. **M1 — Event contract:** implemented here; unit tests added, execution pending CI.
2. **M2 — Eyes adapter:** connect the existing LeWM adapter without claiming unsupported
   camera capture or official-backend compatibility.
3. **M3 — Ears adapter:** connect existing audio preprocessing and MusicNN work without
   enabling microphone capture by default.
4. **M4 — Brain ingestion:** add an explicit event-to-evidence bridge with source lineage.
5. **M5 — Memory adapter:** integrate hierarchical memory behind an opt-in interface.
6. **M6 — Apple Cider orchestration:** map work orders and review outcomes to Cortex tasks;
   do not duplicate its evidence store or weaken its gates.
7. **M7 — Cross-modal reasoning:** require time alignment, schema checks, and calibrated
   uncertainty before fusion.
8. **M8 — Security and release:** validate offline behavior, restart persistence, failure
   isolation, dependency provenance, and end-to-end tests.

## Acceptance criteria

- Invalid schema versions, modalities, timestamps, hashes, and remote payload references fail closed.
- Every observation retains source and producer identifiers.
- Missing evidence remains `UNKNOWN`; no default path upgrades model output to verified.
- Existing feature branches and open pull requests remain untouched.
- Tests and CI results are reported with exact commit SHA and run identifiers.
