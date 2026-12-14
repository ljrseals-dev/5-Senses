# Project Cortex temporal alignment

`align_cross_modal_events()` is the first conservative M7 primitive. It accepts
already validated `SensoryEvent` objects or strict v1 mappings and creates
non-overlapping, UTC-normalized temporal buckets.

A bucket becomes a `TemporalAssociation` only when it contains at least two
distinct modalities and spans no more than the configured time window. The
result retains event IDs and modality names. Events not participating in a
cross-modal bucket are returned as unaligned IDs.

## Epistemic boundary

- Time proximity is not semantic agreement or causation.
- Associations are always `UNKNOWN` with confidence unset.
- Event truth statuses are never promoted or combined.
- No media payloads are opened, decoded, or fetched.
- No model, embedding index, or network service is called.
- The algorithm is deterministic and non-overlapping; it is not a general
  probabilistic sensor-fusion engine.

This establishes timestamp alignment only. Semantic fusion, conflict handling,
clock-drift estimation, and calibrated uncertainty remain future work.
