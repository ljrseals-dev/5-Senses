# BODY OF SECRETS — Apple Cider build roadmap

**Target:** `ljrseals-dev/5-Senses`  
**Working branch:** `apple-cider/5-senses-autonomous-build`  
**Starting target HEAD:** `e2310cffcdaa5bc9556fc694a02c1570f35d12c2`  
**Inventory:** [APPLE_CIDER_BUILD_INVENTORY.json](APPLE_CIDER_BUILD_INVENTORY.json)  
**Status:** Initial inventory committed; implementation milestones not yet verified.

## Ground rules

- `main` remains authoritative and is never modified directly.
- Preserve all existing branches, commits, PRs, project provenance and provider boundaries.
- Specialists receive bounded work orders with dependencies and evidence requirements.
- Architecture/inventory is the first gate. Domain work fans out only after its work order is independently verified.
- Only Apple Cider review roles may mark a work order VERIFIED, and both falsification paths must PASS.
- Never treat file presence, README claims, test definitions, or specialist assertions as runtime proof.
- Offline-first behavior, explicit consent for memory writes, and no speech-triggered privileged operations remain hard constraints.
- Do not require a commercial LLM for the classical core.

## Initial findings and architectural reconciliation

The source tree contains classical neural, associative memory, expert rules, n-gram language, archive, scanning/scouting, music-learning, sensory-event and Cortex acceptance modules.

The documentation is not fully synchronized: `docs/ARCHITECTURE.md` still calls Sensory and Security placeholders, while the later Cortex integration documents describe implemented sensory event contracts, temporal alignment, conflict reporting and security boundaries. The correct reconciliation is not to call Eyes/Ears complete: event-envelope infrastructure exists, while complete Eyes and Ears adapters and local Whisper.cpp runtime integration remain partial or unverified.

The Cortex acceptance harness is explicitly dependency-injected. It does not itself install, import, launch, or prove a live multi-repository Apple Cider runtime. The integration must remain adapter-based; no circular dependency or copied Apple Cider implementation should be added to 5-Senses.

## Milestones

| ID | Workstream | Specialist | Dependencies | Initial status |
|---|---|---|---|---|
| M0 | Inventory, architecture and interfaces | architecture_integrator | none | IMPLEMENTED_NOT_VERIFIED |
| M1 | MLP/Hopfield algorithms, numerical stability and persistence | classical_neural_specialist | M0 verified | BLOCKED |
| M2 | Memory recovery, deduplication, provenance and controlled updates | associative_memory_specialist | M0 verified | BLOCKED |
| M3 | Rule provenance, inference traces, conflicts and truth-status | expert_systems_specialist | M0 verified | BLOCKED |
| M4 | N-gram corpus pipeline, training, generation and held-out evaluation | language_model_specialist | M0 verified | BLOCKED |
| M5 | BM25 retrieval, integrity, source tracking and citations | archive_retrieval_specialist | M0 verified | BLOCKED |
| M6 | Eyes/Ears adapters, local audio and transcription provenance | sensory_systems_specialist | M0 verified | BLOCKED |
| M7 | Shared byte-level text/MIDI experiments and ablations | multimodal_representation_specialist | M0 verified | BLOCKED |
| M8 | Dependency, artifact, serialization, filesystem and offline audit | security_privacy_specialist | M0 verified | BLOCKED |
| M9 | Integrated test matrix, reproducibility and performance baselines | verification_specialist | M1-M8 verified | BLOCKED |
| M10 | Adversarial falsification and blind replay | review_falsifier + review_attack_validator | M1-M9 evidence | BLOCKED |
| M11 | Integration PR and release decision | conductor + reviewers | M10 PASS/PASS | BLOCKED |

“BLOCKED” means not yet eligible for execution under the staged dependency plan; it does not mean the existing subsystem is absent.

## Required deliverables

### M0 — Architecture and integration

- Complete source/test/docs/workflow/dependency inventory.
- Module and interface map, including public APIs and provider boundaries.
- Dependency graph and architecture diagram.
- Compatibility review against existing Cortex, music, scouting and offline C++ work.
- Contradiction ledger for stale or conflicting docs.
- Exact baseline test/lint commands and outputs, or explicit NOT RUN.

### M1–M8 — Domain work

Every work order must include:
- exact files and symbols inspected;
- current behavior and implementation status;
- changes proposed, with evidence and provenance;
- reproducible tests or experiments;
- offline/network and data-handling behavior;
- limitations and unresolved questions.

M7 must compare shared byte-level modeling against explicit baselines. It must include raw text bytes, MIDI bytes, modality markers, marker-on/marker-off ablation, file-held-out splits, deterministic arithmetic round trips, and content-addressed manifests. No claim of a shared representation is accepted without measured evidence.

M8 must inspect dependency lock/provenance, package metadata, model/checkpoint formats, unsafe deserialization, filesystem/network boundaries, telemetry, plugin boundaries and runtime permissions. Untrusted artifacts must not be downloaded or executed as part of the audit.

### M9 — Verification

Run the actual repository test and lint commands in a reproducible environment. Include integration, numerical, persistence/restart, corruption, determinism, offline/network-denial, security-boundary, multimodal and performance tests. Record exact command lines, exit codes, stdout/stderr references, environment and commit SHA.

### M10 — Independent falsification

- Gate A: adversarial reviewer attempts to invalidate assumptions, interfaces, test coverage, security claims and documentation.
- Gate B: blind reviewer receives the specification and evidence, not the implementer's conclusion, and independently reproduces the verification.
- Both must PASS. Preserve failures and corrective work orders; do not waive or reinterpret failed gates.

## Execution record

- Target main HEAD inspected: `e2310cffcdaa5bc9556fc694a02c1570f35d12c2`.
- Target working branch created from that exact SHA and rechecked at the same SHA before this inventory commit.
- Inventory commit: see branch history; no source implementation files have been changed in 5-Senses by this initial inventory.
- Baseline tests/lint on the untouched target baseline in this active session: NOT RUN. Fresh working-branch CI completed successfully on commit `91255ac7d165cc4ce10ba015c78a2fc028b367e1`: Python CI run `49643816733` and regression/lint run `49643816759`; each matrix covered Python 3.10, 3.11 and 3.12. Logs show `216 passed` on each Python version. Python CI also compiled the package, smoke-tested CLI entry points, built and installed wheel/sdist artifacts, passed Ruff and mypy; the changed-Python-file lint workflow found no changed `.py` files.
- Apple Cider orchestration feature branch CI: run `49643554136` passed on commit `1c4899c2fb398d17667d6373bee0df6648815bad`; `compileall` passed and pytest reported `29 passed in 0.63s` on Python 3.11 and 3.12.
- Historical main CI runs previously observed: `49233411031`, `49233411034`; they are not fresh working-branch results.
- No specialist work order has been dispatched or independently verified yet.
- No target PR has been opened and no merge has occurred.

## Immediate blockers and next actions

1. Complete and validate Apple Cider's durable software-build work-order support on its own feature branch.
2. Confirm the Apple Cider CI run for that branch passes before relying on the new planner.
3. Bind the 5-Senses working branch to Apple Cider's durable evidence and work-order stores through explicit adapters.
4. Dispatch M0 to the architecture specialist; do not dispatch M1-M8 until M0 passes both review gates.
5. Continue in durable cycles only while the active execution environment can actually run the specialist executor. If no executor session is available, leave work orders CREATED and report the limitation rather than simulating dispatch.

This roadmap is a plan and evidence index, not a completion certificate.
