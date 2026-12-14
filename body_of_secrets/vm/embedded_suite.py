"""Optional adapter for the Embedded Suite VM v1 C ABI.

The VM is a deterministic bytecode executor, not an LLMProvider. It is loaded
only when explicitly constructed and never downloaded or selected by default.
"""
from __future__ import annotations

import ctypes
from dataclasses import dataclass
from enum import IntEnum
import os
from pathlib import Path
from typing import Any


STACK_SIZE = 256
MAX_PROGRAM_BYTES = 4096
MAX_PRINT_EVENTS = 4096


class VmError(IntEnum):
    OK = 0
    STACK_OVERFLOW = 1
    STACK_UNDERFLOW = 2
    TRUNCATED = 3
    BAD_OPCODE = 4
    NO_HALT = 5
    ARITH_OVERFLOW = 6
    INVALID_ARGUMENT = 7
    INVALID_STATE = 8


_ERROR_TEXT = {
    VmError.OK: "ok",
    VmError.STACK_OVERFLOW: "stack overflow",
    VmError.STACK_UNDERFLOW: "stack underflow",
    VmError.TRUNCATED: "truncated instruction",
    VmError.BAD_OPCODE: "unknown opcode",
    VmError.NO_HALT: "program ended without HALT",
    VmError.ARITH_OVERFLOW: "signed 32-bit arithmetic overflow",
    VmError.INVALID_ARGUMENT: "invalid VM initialization arguments",
    VmError.INVALID_STATE: "invalid VM execution state",
}


class _VMResult(ctypes.Structure):
    _fields_ = [
        ("stack", ctypes.c_int32 * STACK_SIZE),
        ("sp", ctypes.c_uint32),
        ("pc", ctypes.c_uint32),
        ("halted", ctypes.c_int32),
        ("error", ctypes.c_int32),
    ]


_PrintCallback = ctypes.CFUNCTYPE(None, ctypes.c_int32, ctypes.c_void_p)


@dataclass(frozen=True)
class VMExecutionResult:
    error: VmError
    halted: bool
    pc: int
    stack: tuple[int, ...]
    printed: tuple[int, ...]

    @property
    def ok(self) -> bool:
        return self.error is VmError.OK

    @property
    def error_message(self) -> str:
        return _ERROR_TEXT[self.error]


def _local_library(value: str | os.PathLike[str]) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError("Embedded Suite VM library path must be absolute.")
    if path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK):
        raise RuntimeError(
            f"Embedded Suite VM library must be a readable, non-symlink regular file: {path}"
        )
    return path.resolve(strict=True)


class EmbeddedSuiteVM:
    """Explicit, local-only binding to the Embedded Suite VM v1 C ABI.

    The adapter accepts raw v1 bytecode, not VMB1 image files. Image parsing
    and CRC validation remain the responsibility of the image/firmware layer.
    """

    def __init__(self, library_path: str | os.PathLike[str]) -> None:
        self.library_path = _local_library(library_path)
        self._lib: Any | None = None

    def _load(self) -> None:
        if self._lib is not None:
            return
        try:
            lib = ctypes.CDLL(str(self.library_path))
        except OSError as exc:
            raise RuntimeError(f"Unable to load Embedded Suite VM library: {exc}") from exc
        try:
            version_fn = lib.vm_abi_version
        except AttributeError as exc:
            raise RuntimeError("Embedded Suite VM library is missing vm_abi_version.") from exc
        version_fn.argtypes = []
        version_fn.restype = ctypes.c_uint32
        if version_fn() != 1:
            raise RuntimeError("Unsupported Embedded Suite VM C ABI version; expected 1.")
        try:
            fn = lib.vm_execute
        except AttributeError as exc:
            raise RuntimeError("Embedded Suite VM library is missing vm_execute.") from exc
        fn.argtypes = [
            ctypes.POINTER(ctypes.c_uint8),
            ctypes.c_int32,
            _PrintCallback,
            ctypes.c_void_p,
            ctypes.POINTER(_VMResult),
        ]
        fn.restype = ctypes.c_int32
        self._lib = lib

    def execute(self, bytecode: bytes | bytearray | memoryview) -> VMExecutionResult:
        if not isinstance(bytecode, (bytes, bytearray, memoryview)):
            raise TypeError("bytecode must be bytes-like.")
        code = bytes(bytecode)
        if len(code) > MAX_PROGRAM_BYTES:
            raise ValueError(f"bytecode exceeds the {MAX_PROGRAM_BYTES}-byte VM payload limit.")

        self._load()
        assert self._lib is not None
        storage = ctypes.create_string_buffer(code, max(1, len(code)))
        code_ptr = ctypes.cast(storage, ctypes.POINTER(ctypes.c_uint8))
        native_result = _VMResult()
        printed: list[int] = []

        def capture(value: int, _context: int | None) -> None:
            if len(printed) < MAX_PRINT_EVENTS:
                printed.append(int(value))

        callback = _PrintCallback(capture)
        status = int(
            self._lib.vm_execute(
                code_ptr, len(code), callback, None, ctypes.byref(native_result)
            )
        )
        try:
            error = VmError(int(native_result.error))
        except ValueError as exc:
            raise RuntimeError(
                f"Embedded Suite VM returned unknown error code {native_result.error}."
            ) from exc
        if status != int(error):
            raise RuntimeError(
                f"Embedded Suite VM ABI status mismatch: return={status}, result={int(error)}."
            )
        if native_result.sp > STACK_SIZE or native_result.pc > len(code):
            raise RuntimeError("Embedded Suite VM returned out-of-range execution state.")

        return VMExecutionResult(
            error=error,
            halted=bool(native_result.halted),
            pc=int(native_result.pc),
            stack=tuple(int(native_result.stack[i]) for i in range(native_result.sp)),
            printed=tuple(printed),
        )

    def close(self) -> None:
        """Drop the ctypes library reference; safe to call repeatedly."""
        self._lib = None

    def __enter__(self) -> "EmbeddedSuiteVM":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
