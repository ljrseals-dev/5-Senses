# Optional Embedded Suite VM integration

5-Senses exposes an explicit optional binding to the Embedded Suite VM v1 C
API. It is a deterministic bytecode executor, **not** an LLM provider and is
not selected by `default_provider()`.

## Upstream pin

- Repository: `ljrseals-dev/embedded-suite`
- VM C API source commit: `9afeeb3963ed2d4d07a8cea15dcee9bf89a6b420`
- API: `vm_execute(code, size, print_callback, context, result)`

The upstream correctness PR is
https://github.com/ljrseals-dev/embedded-suite/pull/1. The library must export ABI version 1 through `vm_abi_version()` and the
`vm_execute()` entry point.

## Build a local shared library (Linux)

From a local checkout of the pinned upstream commit:

```sh
git checkout 9afeeb3963ed2d4d07a8cea15dcee9bf89a6b420
cc -std=c11 -O2 -fPIC -shared -Icommon -Ifirmware \
  firmware/vm.c tests/vm_console_stub.c -o libembedded_suite_vm.so
```

The build is deliberately separate: 5-Senses does not download, compile,
vendor, or execute upstream code automatically. Inspect and build the source
locally before configuring the library path.

## Use

```python
from body_of_secrets.vm import EmbeddedSuiteVM

with EmbeddedSuiteVM("/absolute/path/libembedded_suite_vm.so") as vm:
    result = vm.execute(bytes([0x01, 5, 0x01, 10, 0x02, 0x03, 0x00]))
    if not result.ok:
        raise RuntimeError(result.error_message)
    print(result.stack, result.printed)
```

The byte sequence above is PUSH 5, PUSH 10, ADD, PRINT, HALT. The adapter
accepts raw bytecode only; VMB1 image-header and CRC verification remain
upstream image-loader responsibilities.

## Safety and limitations

- The library is loaded lazily and only from an explicit absolute local path.
- Symlink library paths are rejected; no network access or subprocess is used.
- Bytecode input is capped at 4096 bytes.
- The current v1 instruction set is linear and has no branches or loops.
- PRINT callbacks are synchronous; results include final stack and printed values.
- The native library is executable code. A path check is not a binary
  authenticity or supply-chain verification mechanism; verify the source and
  build artifact independently.
- The adapter does not add a default Brain provider or alter current reasoning,
  memory, archive, language, or music behavior.
- Linux shared-library build is documented first. Other platform builds and
  physical embedded hardware remain separate qualification work.
