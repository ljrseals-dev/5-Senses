# Experimental llama.ttf Brain backend

Status: experimental adapter boundary; not a bundled HarfBuzz/WASM runtime.

## What this integrates

The Brain can select a local executable implementing the bridge protocol below.
The adapter is intentionally opt-in and implements the existing
`LLMProvider.complete(system, user) -> str` interface. It does not replace the
classical Brain, Archive, n-gram model, or any existing inference engine.

The bridge executable is a separate component that must be built, reviewed,
and installed by the workstation operator. This repository does not download,
build, or execute upstream code automatically.

## Bridge protocol

The adapter starts exactly the configured executable (no shell) and sends one
UTF-8 JSON object on stdin:

```json
{"system":"...","user":"..."}
```

The executable writes one UTF-8 JSON object to stdout:

```json
{"text":"generated response"}
```

A non-zero exit, timeout, malformed JSON, empty text, or oversized request or
response fails closed with an exception. The child receives only a small
allowlist of environment variables; application API keys are not inherited.
The executable must be an absolute path and an executable regular file.

This is a local integration contract, not a claim that upstream llama.ttf ships
such a command-line bridge. A HarfBuzz/WASM bridge must implement the contract
using a verified HarfBuzz build with the WASM shaper enabled and a compatible
WASM runtime. No global `LD_PRELOAD`, daemon, network listener, or automatic
model download is used.

## AlmaLinux / Rocky Linux 9 and 10

Keep the bridge installation in a dedicated, operator-owned prefix, for
example `/opt/5-senses/llama-ttf/`. Build HarfBuzz and the WASM runtime from
reviewed upstream source using distro-supported build tools. Record source
revision, build flags, compiler versions, artifact SHA-256 hashes, and license
notices. Verify the actual WASM-shaper and reference-types configuration
against the upstream build documentation before enabling the backend.

Do not copy arbitrary prebuilt shared libraries into system directories.
Do not set system-wide `LD_PRELOAD` or `LD_LIBRARY_PATH`. Do not run the
bridge as root. Keep model/font files read-only and owned by the installing
operator. This repository does not yet provide a validated EL9/EL10 bridge
build recipe or a signed upstream binary.

## Enable explicitly

After installing and auditing a compatible bridge executable:

```sh
export BOS_PROVIDER=llama_ttf
export BOS_LLAMA_TTF_RUNNER=/opt/5-senses/llama-ttf/bin/brain-bridge
export BOS_LLAMA_TTF_TIMEOUT=30
body-of-secrets ask "your question" --mode HYBRID
```

The backend is only consulted in provider-enabled modes (RESEARCH, AUDIT,
HYBRID). CLASSICAL, ARCHIVE, and AUTO retain their existing provider-isolation
behavior. Leave `BOS_PROVIDER` unset to preserve normal provider selection.

## Verification status

The adapter contract can be tested with a local stub executable. End-to-end
inference remains unverified until a real HarfBuzz/WASM bridge is built and
tested against the upstream font/model. No runtime dependency is added to the
Python package.
