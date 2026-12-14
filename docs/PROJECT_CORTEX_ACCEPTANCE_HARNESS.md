# Project Cortex offline acceptance harness

## Purpose

`body_of_secrets.cortex.acceptance.run_cortex_acceptance()` composes the
local 5-Senses stages into one explicitly invoked acceptance flow:

1. Validate sensory event envelopes.
2. Perform bounded cross-modal temporal alignment.
3. Report only caller-declared feature disagreements; reports remain
   `UNRESOLVED`, `UNKNOWN`, and confidence-free.
4. Translate events into Brain evidence records.
5. Optionally call a memory adapter, only when
   `enable_memory_ingest=True` and a callback is supplied.
6. Pass serialized event envelopes to an injected evidence adapter.
7. Pass returned evidence IDs to an injected work-order staging adapter.
8. Require the returned work order to remain in `CREATED` state.

## Adapter binding

The memory callback can be bound to
`MemoryAgent.on_sensory_event` from the
`hierarchical-memory-agent` Cortex adapter branch.

The evidence callback can be a closure around
`apple-cider.evidence.cortex.ingest_cortex_event`, supplying its
`EvidenceStore` and caller-selected local evidence reference.

The work-order callback can be a closure around
`apple-cider.orchestration.cortex.stage_cortex_work_order`, supplying
the configured `Conductor` and a registry-approved specialist.

The harness intentionally has no import-time dependency on either repository.
This avoids package coupling and circular imports; adapters are supplied by the
integrating application. It does not dynamically import, install, or launch
external repositories.

## Safety and evidence boundaries

- Memory ingestion is off by default. Merely passing a memory callback does not
  enable writes.
- Payload references are transported as strings only. The harness never opens,
  fetches, hashes, copies, or decodes referenced media.
- Brain evidence retains the original `content_sha256` media digest.
- The evidence adapter's `sha256` is separately checked as an envelope digest;
  the two digest fields are never conflated.
- Disagreement records remain unresolved and do not alter event truth status.
- The work-order adapter must return a `CREATED` work order. The harness does
  not call dispatch, specialists, or review transitions.
- Apple Cider's independent review/falsification gates remain owned by
  Apple Cider and are not reimplemented or bypassed here.

## Validation scope

`tests/test_project_cortex_acceptance.py` uses deterministic fake downstream
adapters to exercise the contract boundaries. It validates orchestration
behavior, not a live multi-repository runtime. Full integration validation
requires the integrating application to bind the actual memory and Apple Cider
adapters and run their own repository CI.

## Example binding in an integrating application

The following illustrates the adapter wiring without making these imports
dependencies of 5-Senses:

```python
from body_of_secrets.cortex import run_cortex_acceptance
from senses_memory.agent import MemoryAgent
from evidence.cortex import ingest_cortex_event
from evidence.store import EvidenceStore
from orchestration.conductor import Conductor
from orchestration.cortex import stage_cortex_work_order
from orchestration.scope import Scope

memory = MemoryAgent(db_path=":memory:")
evidence_store = EvidenceStore(":memory:")
scope = Scope(allowed_specialists={"report_writer"})
conductor = Conductor(evidence_store, scope)
result = run_cortex_acceptance(
    events,
    comparison_keys=("shared_state",),
    memory_ingest=memory.on_sensory_event,
    enable_memory_ingest=True,  # explicit consent to persist sensory metadata
    evidence_ingest=lambda event: ingest_cortex_event(
        evidence_store, event, evidence_payload_ref="evidence/cortex-events"
    ),
    stage_work_order=lambda evidence_ids: stage_cortex_work_order(
        conductor, "report_writer", evidence_ids
    ),
)
assert result.work_order.state.value == "created"
```

The importing application must provide its own configured `EvidenceStore`,
`Conductor`, `Scope`, and registry-approved specialist. The snippet is a
wiring example, not a claim that these separate packages are installed or
tested together by this repository's CI.
