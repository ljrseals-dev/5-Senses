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

The adapter starts the configured executable (no shell) and sends one UTF-8
JSON object on stdin:

```json
{"system":"...","user":"..."}
```

The executable writes one UTF-8 JSON object to stdout:

```json
{"text":"generated response"}
```

This is the basic handoff shape, not the complete v0.1 conformance contract.
The current provider code has not yet been demonstrated to enforce the full
requirements for ownership/mode validation, race-resistant descriptor
execution, exact environment allowlisting, byte-bounded streaming I/O,
process-group cleanup, strict framing, or a 60-second default timeout.

See [LLAMA-TTF-BRIDGE-SPEC.md](LLAMA-TTF-BRIDGE-SPEC.md) for the v0.1 draft,
including the agreed security clarifications and explicitly unresolved §6
environment-variable definitions.

This is a local integration contract, not a claim that upstream llama.ttf ships
such a command-line bridge. A HarfBuzz/WASM bridge must implement the contract
using a verified HarfBuzz build with the WASM shaper enabled and a compatible
WASM runtime. No global `LD_PRELOAD`, daemon, network listener, or automatic
model download is intended.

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

The timeout example is an explicit operator override, not the v0.1 default.
The v0.1 draft specifies a 60-second provider default.

The backend is only consulted in provider-enabled modes (RESEARCH, AUDIT,
HYBRID). CLASSICAL, ARCHIVE, and AUTO retain their existing provider-isolation
behavior. Leave `BOS_PROVIDER` unset to preserve normal provider selection.

## Verification status

The adapter contract can be tested with a local stub executable. End-to-end
inference remains unverified until a real HarfBuzz/WASM bridge is built and
tested against the upstream font/model. No runtime dependency is added to the
Python package. The v0.1 draft is a proposal; it is not evidence that the
provider or a bridge currently passes its requirements.
