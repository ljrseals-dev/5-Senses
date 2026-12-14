# Project Cortex live adapter integration

## Integration target

This test lane binds the 5-Senses acceptance flow to the actual adapter
implementations in two separate repositories:

- `hierarchical-memory-agent` at
  `332679fbaa76ab4d9e5716b0d4ea164db35eaeef`.
- `apple-cider` at
  `c1bf10b5f07320f89e23934d739bff2f25636974`.

The GitHub Actions workflow checks out these exact commits. It does not follow
floating branch names or install an unpinned latest version.

## Actual runtime bindings

- `MemoryAgent.on_sensory_event` receives the serialized v1 event mapping.
  The integration test enables this write explicitly and separately verifies
  that a supplied callback remains inactive when the opt-in flag is false.
- `ingest_cortex_event` writes the canonical event envelope to an actual
  `EvidenceStore`. Its envelope SHA-256 is checked separately from the
  original media `content_sha256`.
- `stage_cortex_work_order` uses an actual `Conductor`, explicit
  `Scope(allowed_specialists={"report_writer"})`, and the registry-approved
  report writer. The resulting work order must remain `WOState.CREATED`.

## Boundaries

The tests use synthetic metadata and temporary SQLite databases. They do not
open payload references, access sensors, load model weights, call inference,
dispatch work orders, or transition review state. Conflict reports remain
`UNRESOLVED` / `UNKNOWN` with no confidence value.

Apple Cider remains the owner of specialist authorization, dispatch, and the
independent review/falsification state machine. This test only verifies that
the integration stages a work order and stops.

## Revision update policy

Pinned external revisions are deliberate supply-chain inputs. Updating either
revision requires a reviewed change to this document and the workflow, followed
by the full integration CI lane. A green result applies only to the exact
revisions shown above.
