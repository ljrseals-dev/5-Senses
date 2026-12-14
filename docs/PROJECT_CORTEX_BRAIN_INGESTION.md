# Brain sensory-evidence bridge

**Status:** M4 first slice implemented as a pure adapter in
`body_of_secrets/brain/sensory_evidence.py`.

The bridge validates a `SensoryEvent` (or strict serialized v1 mapping) and
translates it into an immutable `SensoryEvidence` record. It preserves event ID,
modality, observation time, source, producer, truth status, confidence, content
digest, payload reference, and extracted features.

## Deliberate boundaries

- No payload reference is opened or fetched.
- No archive, database, filesystem, device, or network is accessed.
- No model is called and no answer is generated.
- The bridge does not add a `VERIFIED` state or upgrade an event's truth status.
- Translation is explicit and caller-controlled; it is not automatically injected
  into prompts or mixed into the Archive.
- Consumers remain responsible for payload authorization, size/format checks,
  retention, and deletion.

This is a provenance-preserving Brain input boundary, not a completed reasoning,
memory, or cross-modal fusion system.
