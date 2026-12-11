from __future__ import annotations

import ctypes
import os
from pathlib import Path

import pytest

from body_of_secrets.vm.embedded_suite import (
    EmbeddedSuiteVM,
    VmError,
    _VMResult,
)


class _FakeFunction:
    argtypes = None
    restype = None

    def __call__(self, code, size, callback, context, result_ptr):
        del code, context
        callback(42, None)
        result = ctypes.cast(result_ptr, ctypes.POINTER(_VMResult)).contents
        result.stack[0] = 42
        result.sp = 1
        result.pc = size
        result.halted = 1
        result.error = int(VmError.OK)
        return int(VmError.OK)


class _FakeVersion:
    argtypes = None
    restype = None

    def __call__(self):
        return 1


class _FakeLibrary:
    vm_abi_version = _FakeVersion()
    vm_execute = _FakeFunction()


def _library_file(tmp_path: Path) -> Path:
    path = tmp_path / "libembedded_suite_vm.so"
    path.write_bytes(b"test placeholder")
    return path


def test_requires_absolute_library_path() -> None:
    with pytest.raises(ValueError, match="absolute"):
        EmbeddedSuiteVM("relative.so")


def test_rejects_symlink_library(tmp_path: Path) -> None:
    target = _library_file(tmp_path)
    link = tmp_path / "linked.so"
    link.symlink_to(target)
    with pytest.raises(RuntimeError, match="non-symlink"):
        EmbeddedSuiteVM(link)


def test_library_load_is_lazy_and_close_is_idempotent(tmp_path: Path) -> None:
    provider = EmbeddedSuiteVM(_library_file(tmp_path))
    assert provider._lib is None
    provider.close()
    provider.close()


def test_executes_through_c_abi_and_captures_prints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    library = _FakeLibrary()
    monkeypatch.setattr(ctypes, "CDLL", lambda _path: library)
    provider = EmbeddedSuiteVM(_library_file(tmp_path))
    result = provider.execute(bytes([0x01, 42, 0x03, 0x00]))
    assert result.ok
    assert result.halted
    assert result.pc == 4
    assert result.stack == (42,)
    assert result.printed == (42,)


def test_rejects_oversized_and_non_bytes_programs(tmp_path: Path) -> None:
    provider = EmbeddedSuiteVM(_library_file(tmp_path))
    with pytest.raises(TypeError, match="bytes-like"):
        provider.execute("not bytecode")  # type: ignore[arg-type]
    with pytest.raises(ValueError, match="4096"):
        provider.execute(bytes(4097))


def test_reports_vm_faults_as_structured_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class FaultFunction(_FakeFunction):
        def __call__(self, code, size, callback, context, result_ptr):
            del code, size, callback, context
            result = ctypes.cast(result_ptr, ctypes.POINTER(_VMResult)).contents
            result.sp = 0
            result.pc = 1
            result.halted = 0
            result.error = int(VmError.BAD_OPCODE)
            return int(VmError.BAD_OPCODE)

    class FaultLibrary:
        vm_abi_version = _FakeVersion()
        vm_execute = FaultFunction()

    monkeypatch.setattr(ctypes, "CDLL", lambda _path: FaultLibrary())
    result = EmbeddedSuiteVM(_library_file(tmp_path)).execute(b"\x7f")
    assert result.error is VmError.BAD_OPCODE
    assert not result.ok
    assert result.error_message == "unknown opcode"


def test_native_pinned_vm_library_when_configured() -> None:
    library_path = os.environ.get("BOS_TEST_EMBEDDED_VM_LIBRARY")
    if not library_path:
        pytest.skip("native Embedded Suite VM library is not configured in this test job")
    with EmbeddedSuiteVM(library_path) as vm:
        result = vm.execute(bytes([0x01, 5, 0x01, 10, 0x02, 0x03, 0x00]))
        assert result.ok
        assert result.halted
        assert result.stack == (15,)
        assert result.printed == (15,)

        fault = vm.execute(b"\\x7f")
        assert fault.error is VmError.BAD_OPCODE
        assert not fault.halted
