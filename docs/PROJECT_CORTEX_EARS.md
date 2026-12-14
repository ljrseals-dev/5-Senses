# Project Cortex Ears adapter

`body_of_secrets.sensory.musicnn_events.musicnn_analysis_to_event()` converts an
existing MusicNN analysis object into the canonical `SensoryEvent` v1 type.
It is deliberately duck-typed so the event bridge does not import torch or load
the optional MusicNN model.

## Example

```python
from body_of_secrets.sensory.musicnn_events import musicnn_analysis_to_event
from body_of_secrets.sensory.musicnn_adapters import predict_msd_tags

analysis = predict_msd_tags(model, patches)
event = musicnn_analysis_to_event(
    analysis,
    event_id="ears-00042",
    observed_at="2026-12-14T12:00:00Z",
    source="local-file:recording.wav",
    content_sha256=audio_sha256,  # only if already computed by the caller
)
```

## Boundaries

- The adapter receives an already-computed analysis; it does not decode audio,
  access a microphone, open a checkpoint, or hash a file.
- All 50 mean probabilities are validated; top candidate labels are preserved.
- Model outputs remain `UNKNOWN`, confidence is unset, and quality/parity flags
  remain false.
- Predicted tags are candidates, not factual labels or training targets.
- This adapter does not change or merge the existing stacked MusicNN PRs.
