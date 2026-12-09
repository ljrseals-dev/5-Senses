# llama.ttf Bridge Specification (v0.1 DRAFT)

Repository: `ljrseals-dev/5-Senses`  
Related work: PR #30 — Brain llama_ttf provider boundary  
Status: **Draft proposal. Not an implementation or security certification.**

This document records the proposed bridge contract and the security clarifications agreed during review. It does not assert that a bridge exists, that the provider currently enforces every requirement, or that end-to-end inference has been tested.

## 1. Purpose

The bridge is a separate executable configured by `BOS_LLAMA_TTF_RUNNER`. It accepts one generation request from the Brain's `llama_ttf` provider, performs inference through `llama.ttf` (a model embedded in a font and executed through HarfBuzz's WebAssembly shaper), and returns one response.

The provider owns policy. The bridge performs inference only and must not widen the provider's trust boundary.

## 2. Non-goals

- No network access, model downloads, or self-updates.
- No server or daemon mode. Each process handles one request and exits.
- No streaming in v0.1.
- No telemetry, analytics, or recording of prompts or outputs (see §8).

## 3. Process model

| Item | Requirement |
|---|---|
| Invocation | The provider executes the bridge directly, without a shell, using the fixed argument vector `[runner]`. The bridge ignores extra arguments. |
| Path | Absolute path to a regular file, not a symlink; owned by root or the service user; not writable by group or others. |
| Environment | Minimal: `PATH=/usr/bin:/bin`, `LANG=C.UTF-8`, plus only the `LLAMA_TTF_*` variables defined by §6. No API keys or `BOS_*` secrets. |
| stdin | Exactly one UTF-8 JSON object, followed by EOF. Maximum request size: 1 MiB. |
| stdout | Exactly one UTF-8 JSON object followed by one newline. Maximum response size: 4 MiB. No banners, logs, or other stdout content. |
| stderr | At most one short, fixed diagnostic line. It must not contain prompt or generated output text. |
| Timeout | The provider enforces a 60-second default wall-clock limit and sends SIGKILL when the limit expires. The bridge also checks its own `deadline_ms` and stops when it expires. |
| Exit status | Exit code 0 means a valid response was written. Any other exit code is failure; the provider ignores stdout. |

## 4. Agreed security clarifications

These clarifications refine §3 and are part of the proposed v0.1 review baseline.

### 4.1 Executable validation and launch

- Validate that the configured path is absolute, names a regular executable file, and is not a symlink.
- Require ownership by root or the service account that runs the provider.
- Reject files with group-write or other-write permission bits.
- Revalidate immediately before launch.
- Avoid a check-then-execute race where platform support permits: prefer descriptor-based execution (for example, `O_NOFOLLOW` plus `fexecve`, or a reviewed equivalent). If the implementation cannot provide race-resistant execution, document that limitation rather than claiming it is closed.
- Use a fixed argv containing only the executable path; do not invoke a shell or interpret extra arguments.

### 4.2 Environment isolation

Construct the child environment from an explicit allowlist; do not copy the parent environment and delete known secrets afterward.

The baseline values are exactly:

- `PATH=/usr/bin:/bin`
- `LANG=C.UTF-8`
- The specifically defined `LLAMA_TTF_*` variables from §6, and no others.

Do not pass `HOME`, `TMPDIR`, `LD_PRELOAD`, `LD_LIBRARY_PATH`, API credentials, or arbitrary `BOS_*` settings unless a later reviewed revision explicitly establishes a narrowly scoped need. The bridge must not receive provider secrets.

### 4.3 Bounded I/O and child cleanup

- Enforce the 1 MiB stdin and 4 MiB stdout limits in bytes, not Unicode character counts.
- Enforce the stdout limit incrementally while reading. Do not wait for process completion and then measure an unbounded in-memory buffer.
- Apply a bounded byte limit to stderr as well. Do not allow a child to block indefinitely by filling an unread pipe.
- If stdout or stderr exceeds its limit, terminate the child and its process group (or an equivalent containment boundary), then reap it.
- On timeout, send SIGKILL as specified and ensure teardown/reaping is itself bounded. A timed-out grandchild must not be left running.
- Account for the full subprocess lifecycle, including process termination and reaping, within the provider's deadline/teardown policy.

### 4.4 Deadline semantics

Use a monotonic clock for elapsed-time and deadline enforcement. Wall-clock changes must not extend the inference budget.

The provider's default timeout is 60 seconds. The bridge's `deadline_ms` is an additional self-enforced deadline, not permission to exceed the provider's limit. The exact source, origin, and encoding of `deadline_ms` must be defined in §6 before implementation; do not infer a wall-clock epoch or silently invent a deadline value.

### 4.5 Strict framing and failure handling

- Accept exactly one complete UTF-8 JSON object on stdin, then EOF. Reject malformed UTF-8, malformed JSON, non-object top-level values, and requests over 1 MiB.
- Emit exactly one complete UTF-8 JSON object and one newline on stdout, then exit. Reject or treat as failure any extra JSON object, trailing non-whitespace data, extra output line, malformed UTF-8, or response over 4 MiB.
- A successful response must satisfy the response schema defined by the provider/bridge protocol; JSON parseability alone is insufficient.
- Any non-zero exit status is failure. The provider must ignore stdout on non-zero exit, even if it appears to contain valid JSON.
- Partial output, timeout output, and output from a process that is killed or otherwise fails must never be accepted as a response.

### 4.6 Diagnostics and privacy

Diagnostics must be fixed, short, and non-sensitive. Never include prompts, generated text, credentials, environment dumps, filesystem contents, or model data in stderr. The provider may discard stderr entirely.

No prompts or outputs may be written to logs, telemetry, analytics, crash reports, temporary files, or persistent storage by the bridge. Any unavoidable runtime behavior must be documented and reviewed before it is considered compatible with this contract.

## 5. Trust boundary and sandboxing

The provider supervises the bridge but cannot, by itself, guarantee that HarfBuzz, the WASM runtime, or code executed inside that runtime lacks filesystem or network access.

The bridge/runtime and operating-system sandbox must independently enforce the intended restrictions. The implementation review must identify the actual isolation mechanism and its limitations. A statement that the provider has no network code is not proof that the child process has no network egress.

The bridge must not gain policy authority, provider credentials, network access, daemon privileges, or persistent prompt storage. It must not change Brain policy or select a different provider.

## 6. `LLAMA_TTF_*` environment contract — pending definition

Section 6 is intentionally reserved. The exact permitted variable names, types, ranges, defaults, and semantics must be specified before bridge implementation. In particular, define `deadline_ms` precisely, including whether it is a duration or an absolute monotonic deadline and how its origin is shared between provider and bridge.

Until §6 is completed, implementations must not invent additional environment variables or treat unspecified values as authorized.

## 7. Verification requirements

The bridge is not considered conformant until tests demonstrate, at minimum:

- executable path, ownership, permission, symlink, and launch-race handling;
- exact environment allowlisting and absence of API/`BOS_*` secrets;
- stdin and stdout byte limits, including incremental output-limit enforcement;
- bounded stderr handling and fixed diagnostic behavior;
- strict UTF-8, JSON object, newline, and EOF framing;
- non-zero exit handling that ignores stdout;
- timeout, monotonic deadline, process-group cleanup, and bounded reaping;
- no network egress and no persistent prompt/output writes under the selected OS sandbox;
- a real end-to-end inference round trip using a reviewed llama.ttf font/model and the intended HarfBuzz-WASM runtime.

Stub tests validate the provider protocol boundary only. They do not prove HarfBuzz/WASM inference, runtime isolation, or end-to-end functionality.

## 8. Telemetry, logging, and retention

The bridge must not collect telemetry or analytics and must not record prompts or generated outputs. This prohibition includes application logs, debug logs, tracing, metrics labels, crash dumps, temporary files, and persistent caches containing request/response content.

Operational diagnostics, if needed, must be limited to fixed non-sensitive status information and must not reveal user content or secrets. The bridge must not silently enable diagnostic capture through environment variables.

## 9. Current implementation status

PR #30 provides an opt-in Brain provider boundary and a documented JSON handoff. It does **not** include the actual llama.ttf/HarfBuzz-WASM bridge. The current provider implementation has not yet been shown to satisfy all requirements in this draft, including ownership/mode validation, race-resistant descriptor execution, exact environment construction, byte-bounded streaming I/O, process-group cleanup, strict framing, and the 60-second default.

No actual bridge binary, HarfBuzz-WASM inference runtime, or end-to-end inference result is claimed here. Tests and CI must be reported from actual runs; until then, mark them **NOT RUN** or **NOT VERIFIED**.

## 10. Change control

This is a v0.1 draft. Requirements may be refined as the remaining protocol sections are specified and reviewed. Any relaxation of the trust boundary, byte limits, environment allowlist, privacy requirements, or process isolation requires an explicit documented revision. Do not treat this draft as an implementation approval or as permission to install or execute an unreviewed bridge.
