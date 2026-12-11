# First-party offline C++ provider integration

**Status:** Experimental integration; real-model and offline acceptance must be run before qualification.

Upstream: https://github.com/ljrseals-dev/offline-llm-cpp  
Pinned upstream commit: `d1520274f93d92f2b4a1768694c35d8346fd50f1`  
Upstream license: MIT, copyright © 2026 Lewis James Seals Jr. The full upstream notice must accompany copies or substantial portions.

This provider is optional. The default 5-Senses installation does not require the upstream native runtime or a local model.

## Architecture

`body_of_secrets.brain.providers.OfflineCppProvider` implements the existing `LLMProvider.complete(system, user) -> str` protocol. It loads a caller-supplied shared library and model lazily on the first completion call. It uses the public C ABI only; it does not invoke a shell, spawn a subprocess, access the network, download models, or fall back to a remote provider.

The upstream C ABI exposes API version, status strings, model loading, model metadata, byte-BPE tokenization/detokenization, context creation/reset/position, and one-token decode steps with logits. The CLI contains a greedy-generation loop. This adapter implements greedy argmax generation using the exposed logits.

## Explicit limitations

- Greedy argmax only. No temperature, top-k, top-p, or stochastic sampling.
- The inspected public ABI does not expose model-defined EOS metadata or stop-sequence controls. The adapter therefore stops only at `max_tokens`.
- The adapter does not truncate prompts. It rejects prompt-plus-generation lengths that exceed the model context.
- Output bytes must be valid UTF-8; invalid output is rejected, not replaced.
- The model format is the upstream OLLM v1 format; do not assume GGUF, safetensors, or other formats are supported.
- No real model inference, performance benchmark, or network-disabled acceptance is claimed by this change until those tests are run with an actual native build and a provenance-documented model.

## Installation

Build the pinned upstream source using its documented CMake process on the target platform. Install the resulting shared library and a model file locally. Record SHA-256 hashes for both artifacts and retain the build compiler/configuration details.

Do not use an unpinned upstream branch for reproducible deployment. Do not use model artifacts whose source, license, and hash cannot be established.

## Configuration and use

The provider is opt-in through the existing provider selector. Set all three variables explicitly:

```bash
BOS_PROVIDER=offline_cpp
BOS_OFFLINE_CPP_LIBRARY=/absolute/path/to/libollm.so
BOS_OFFLINE_CPP_MODEL=/absolute/path/to/model.ollm
BOS_OFFLINE_CPP_MAX_TOKENS=128
BOS_OFFLINE_CPP_THREADS=4
# Optional; must not exceed the model's n_ctx:
BOS_OFFLINE_CPP_CONTEXT_LIMIT=2048
```

The settings are read when the application configuration is loaded. Invalid numeric values fail during configuration parsing. The provider selection does not fall back to an API provider if the offline paths are missing.

Alternatively, construct the provider explicitly; the default provider selection is not changed:

```python
from body_of_secrets.brain.providers import OfflineCppProvider

provider = OfflineCppProvider(
    library_path="/opt/5-senses/lib/libollm.so",
    model_path="/models/local-model.ollm",
    max_tokens=128,
    threads=4,
)
try:
    text = provider.complete("System instructions", "User prompt")
finally:
    provider.close()
```

The library and model paths must be absolute, readable, regular, non-symlink files. The model is loaded with `OLLM_LOAD_NO_MMAP` to avoid the upstream documented mapped-file truncation hazard while the model is in use. Model and context allocations are capped by constructor options.

## Security and provenance

The adapter itself performs no network operations and has no download path. This is a code-level property, not a completed network-isolation test. The upstream project documents no-network build/runtime goals and a known mapped-file hazard; this adapter requests buffered model loading. The native library remains executable native code and must be built from the pinned source with a trusted toolchain. A source commit does not establish the provenance or safety of a model file.

## Test status

Unit tests can verify path validation, configuration bounds, and lazy loading with a fake ABI boundary. Such tests do not establish that a real native library or model works. Native ABI smoke tests, real-model inference, offline sandbox acceptance, sanitizer runs, and platform-specific qualification remain separate requirements.

## Upstream attribution

The native runtime and OLLM model format are from Lewis James Seals Jr.'s first-party `ljrseals-dev/offline-llm-cpp` repository. This adapter is a separate 5-Senses integration layer and does not claim authorship of the upstream inference engine.
