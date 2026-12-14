# Verified local llama.cpp provider

## Purpose

`VerifiedLlamaCppServerProvider` implements the existing
`LLMProvider.complete(system, user) -> str` boundary for an operator-managed
llama.cpp server. It verifies a local GGUF artifact before sending requests to
a strictly loopback-only OpenAI-compatible endpoint.

It does not download weights, launch or stop llama.cpp, build native code,
select quantization, change server flags, or fall back to a hosted provider.

## Required inputs

1. A local LLM-models manifest with schema version `1.0`.
2. A local GGUF artifact whose filename, optional byte size, and digest match
   the selected manifest entry.
3. An artifact entry marked `validation.status = "verified"` and declaring
   `llama.cpp` in `supported_backends`.
4. An independently provisioned lowercase SHA-256 pin. This must come from a
   trusted channel separate from the artifact download and its adjacent
   manifest. Copying the digest out of the same untrusted manifest is not an
   independent trust decision.
5. An already-running llama.cpp server bound to `127.0.0.1` or `::1`, with
   the configured served model ID visible from `GET /v1/models`.

The local manifest's verified label is not itself a signature or trust anchor.
This adapter compares its digest to the independent operator pin and hashes
the local file in bounded chunks. It does not implement publisher signature
verification or license-policy approval.

## Explicit configuration

Set these variables only when intentionally selecting the local runtime:

```bash
export BOS_PROVIDER=llama_cpp_server
export BOS_LLAMA_CPP_MANIFEST=/srv/llm-models/manifests/example.manifest.json
export BOS_LLAMA_CPP_MODEL_PATH=/srv/llm-models/weights/model-Q4_K_M.gguf
export BOS_LLAMA_CPP_ARTIFACT_ID=model-q4km
export BOS_LLAMA_CPP_TRUSTED_SHA256=<independently-provisioned-lowercase-sha256>
export BOS_LLAMA_CPP_SERVED_MODEL_ID=local-model
export BOS_LLAMA_CPP_BASE_URL=http://127.0.0.1:8080/v1
export BOS_LLAMA_CPP_MAX_TOKENS=512
export BOS_LLAMA_CPP_TEMPERATURE=0.2
export BOS_LLAMA_CPP_TIMEOUT=120
```

Then the ordinary Brain provider selection can construct the adapter:

```python
from body_of_secrets.brain import Engine

answer = Engine(require_llm=True).ask(
    "Your question",
    mode="HYBRID",
)
```

Alternatively, construct `VerifiedLlamaCppServerProvider` directly and pass it
to `Engine(provider=...)`. Missing configuration fails closed. This provider
does not use OpenAI or Anthropic credentials.

## Runtime and weight boundaries

- The artifact must be GGUF and the manifest must declare llama.cpp support.
- The adapter sends HTTP requests only to a literal loopback IP address. It
  rejects remote hosts, credentials, URL query/fragment data, and redirects
  (non-2xx responses fail).
- It verifies the artifact SHA-256 during construction and rechecks the file
  if its device/inode/size/mtime fingerprint changes before a completion.
- It confirms that the local server advertises the configured model ID.
- It records the model/artifact identity, digest, quantization label, endpoint,
  and the explicit fact that the server's loaded bytes are not attested.
- The OpenAI-compatible API does not prove which exact path or bytes the
  server loaded. An advertised model ID is not proof of weight identity.
- The adapter cannot confirm mmap, CPU/GPU offload, accelerator selection,
  RAM/VRAM allocation, runtime version, or performance. Those require
  independent runtime inspection and measurement.

For llama.cpp, operators may configure GGUF memory mapping and CPU/GPU
offload at server launch. This adapter neither sets nor verifies those flags.
KTransformers/SGLang and AMXINT4/MoE execution are not implemented by this
provider; they require separately reviewed adapters and compatibility evidence.

## Tests and claims

`tests/test_llama_cpp_provider.py` uses synthetic GGUF-like bytes and a local
HTTP protocol stub. It tests manifest/hash gates, loopback restrictions,
model-ID matching, response handling, and explicit provider selection. It
does not load a real model or prove llama.cpp inference.

No production model weight, runtime binary, GPU, or hardware benchmark is
included in this change. No inference performance or model quality claim is
made.
