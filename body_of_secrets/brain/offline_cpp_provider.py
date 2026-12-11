"""Optional local provider for the first-party offline-llm-cpp runtime.

The native library and model are loaded only on the first completion request.
No download, subprocess, remote fallback, or implicit model selection occurs.
"""
from __future__ import annotations

import ctypes
import math
import os
from pathlib import Path
from typing import Any

_OK = 0
_BUFFER_TOO_SMALL = 12
_LOAD_NO_MMAP = 1


class _LoadOptions(ctypes.Structure):
    _fields_ = [("flags", ctypes.c_uint32), ("max_alloc_bytes", ctypes.c_uint64)]


class _ContextOptions(ctypes.Structure):
    _fields_ = [
        ("n_threads", ctypes.c_uint32),
        ("flags", ctypes.c_uint32),
        ("max_alloc_bytes", ctypes.c_uint64),
    ]


class _ModelInfo(ctypes.Structure):
    _fields_ = [
        ("vocab", ctypes.c_uint32), ("dim", ctypes.c_uint32),
        ("n_layers", ctypes.c_uint32), ("n_heads", ctypes.c_uint32),
        ("n_kv_heads", ctypes.c_uint32), ("ffn_dim", ctypes.c_uint32),
        ("n_ctx", ctypes.c_uint32), ("dtype", ctypes.c_uint32),
        ("is_mapped", ctypes.c_uint32), ("file_size", ctypes.c_uint64),
    ]


def _local_regular_file(value: str | os.PathLike[str], label: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise ValueError(f"{label} must be an absolute path.")
    if path.is_symlink() or not path.is_file() or not os.access(path, os.R_OK):
        raise RuntimeError(f"{label} must be a readable, non-symlink regular file: {path}")
    return path.resolve(strict=True)


class OfflineCppProvider:
    """Greedy-argmax adapter implementing LLMProvider.complete(system, user).

    The inspected upstream ABI exposes model loading, byte-BPE tokenization,
    context management, decode steps, and logits. Sampling, temperature,
    stop strings, and model-defined EOS metadata are not exposed and are not
    simulated here.
    """

    MAX_INPUT_BYTES = 1_000_000
    MAX_GENERATED_TOKENS = 4096
    MAX_NATIVE_ALLOCATION = 8 * 1024**3

    def __init__(
        self,
        library_path: str | os.PathLike[str],
        model_path: str | os.PathLike[str],
        *,
        max_tokens: int = 256,
        context_limit: int | None = None,
        threads: int = 1,
        max_model_bytes: int = 8 * 1024**3,
        max_context_bytes: int = 4 * 1024**3,
    ) -> None:
        self.library_path = _local_regular_file(library_path, "Native library")
        self.model_path = _local_regular_file(model_path, "Model")
        if not 1 <= max_tokens <= self.MAX_GENERATED_TOKENS:
            raise ValueError(f"max_tokens must be in [1, {self.MAX_GENERATED_TOKENS}].")
        if context_limit is not None and context_limit < 1:
            raise ValueError("context_limit must be positive.")
        if not 1 <= threads <= 256:
            raise ValueError("threads must be in [1, 256].")
        if not 1 <= max_model_bytes <= self.MAX_NATIVE_ALLOCATION:
            raise ValueError("max_model_bytes is outside the supported safety bound.")
        if not 1 <= max_context_bytes <= self.MAX_NATIVE_ALLOCATION:
            raise ValueError("max_context_bytes is outside the supported safety bound.")
        self.max_tokens = max_tokens
        self.context_limit = context_limit
        self.threads = threads
        self.max_model_bytes = max_model_bytes
        self.max_context_bytes = max_context_bytes
        self._lib: Any | None = None
        self._model: ctypes.c_void_p | None = None
        self._info: _ModelInfo | None = None

    def _load(self) -> None:
        if self._model is not None:
            return
        try:
            lib = ctypes.CDLL(str(self.library_path))
        except OSError as exc:
            raise RuntimeError(f"Unable to load offline-llm-cpp library: {exc}") from exc

        lib.ollm_api_version.argtypes = []
        lib.ollm_api_version.restype = ctypes.c_uint32
        lib.ollm_status_str.argtypes = [ctypes.c_int]
        lib.ollm_status_str.restype = ctypes.c_char_p
        lib.ollm_load_model.argtypes = [
            ctypes.c_char_p, ctypes.POINTER(_LoadOptions), ctypes.POINTER(ctypes.c_void_p)
        ]
        lib.ollm_load_model.restype = ctypes.c_int
        lib.ollm_model_free.argtypes = [ctypes.c_void_p]
        lib.ollm_model_free.restype = None
        lib.ollm_model_get_info.argtypes = [ctypes.c_void_p, ctypes.POINTER(_ModelInfo)]
        lib.ollm_model_get_info.restype = ctypes.c_int
        lib.ollm_tokenize.argtypes = [
            ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t,
            ctypes.POINTER(ctypes.c_int32), ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
        ]
        lib.ollm_tokenize.restype = ctypes.c_int
        lib.ollm_detokenize.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_int32), ctypes.c_size_t,
            ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)
        ]
        lib.ollm_detokenize.restype = ctypes.c_int
        lib.ollm_context_new.argtypes = [
            ctypes.c_void_p, ctypes.POINTER(_ContextOptions), ctypes.POINTER(ctypes.c_void_p)
        ]
        lib.ollm_context_new.restype = ctypes.c_int
        lib.ollm_context_free.argtypes = [ctypes.c_void_p]
        lib.ollm_context_free.restype = None
        lib.ollm_decode_step.argtypes = [
            ctypes.c_void_p, ctypes.c_int32, ctypes.POINTER(ctypes.c_float)
        ]
        lib.ollm_decode_step.restype = ctypes.c_int

        if lib.ollm_api_version() != 1:
            raise RuntimeError("Unsupported offline-llm-cpp C ABI version; expected version 1.")

        model = ctypes.c_void_p()
        load_options = _LoadOptions(_LOAD_NO_MMAP, self.max_model_bytes)
        status = lib.ollm_load_model(
            str(self.model_path).encode("utf-8"),
            ctypes.byref(load_options), ctypes.byref(model)
        )
        self._check(lib, status, "model load")
        if not model:
            raise RuntimeError("offline-llm-cpp returned a null model handle.")

        info = _ModelInfo()
        status = lib.ollm_model_get_info(model, ctypes.byref(info))
        if status != _OK:
            lib.ollm_model_free(model)
            self._check(lib, status, "model metadata")
        if info.vocab == 0 or info.n_ctx == 0:
            lib.ollm_model_free(model)
            raise RuntimeError("offline-llm-cpp returned invalid model dimensions.")
        if self.context_limit is not None and self.context_limit > info.n_ctx:
            lib.ollm_model_free(model)
            raise ValueError(
                f"Configured context_limit {self.context_limit} exceeds model limit {info.n_ctx}."
            )
        self._lib, self._model, self._info = lib, model, info

    @staticmethod
    def _check(lib: Any, status: int, operation: str) -> None:
        if status == _OK:
            return
        raw = lib.ollm_status_str(status)
        detail = raw.decode("utf-8", "replace") if raw else f"status {status}"
        raise RuntimeError(f"offline-llm-cpp {operation} failed: {detail} ({status}).")

    def _encode(self, data: bytes) -> list[int]:
        assert self._lib is not None and self._model is not None
        needed = ctypes.c_size_t()
        status = self._lib.ollm_tokenize(
            self._model, data, len(data), None, 0, ctypes.byref(needed)
        )
        if status not in (_OK, _BUFFER_TOO_SMALL):
            self._check(self._lib, status, "tokenize size query")
        if needed.value == 0:
            raise ValueError("offline-llm-cpp cannot generate from an empty tokenized prompt.")
        ids = (ctypes.c_int32 * needed.value)()
        status = self._lib.ollm_tokenize(
            self._model, data, len(data), ids, needed.value, ctypes.byref(needed)
        )
        self._check(self._lib, status, "tokenize")
        return [int(ids[i]) for i in range(needed.value)]

    def _decode(self, ids: list[int]) -> str:
        assert self._lib is not None and self._model is not None
        array = (ctypes.c_int32 * len(ids))(*ids)
        needed = ctypes.c_size_t()
        status = self._lib.ollm_detokenize(
            self._model, array, len(ids), None, 0, ctypes.byref(needed)
        )
        if status not in (_OK, _BUFFER_TOO_SMALL):
            self._check(self._lib, status, "detokenize size query")
        output = ctypes.create_string_buffer(needed.value + 1)
        status = self._lib.ollm_detokenize(
            self._model, array, len(ids), output, len(output), ctypes.byref(needed)
        )
        self._check(self._lib, status, "detokenize")
        try:
            return output.raw[:needed.value].decode("utf-8", "strict")
        except UnicodeDecodeError as exc:
            raise RuntimeError("Model output is not valid UTF-8; refusing lossy decoding.") from exc

    def complete(self, system: str, user: str) -> str:
        if not isinstance(system, str) or not isinstance(user, str):
            raise TypeError("system and user prompts must be strings.")
        prompt = (system + "\n\n" + user).encode("utf-8")
        if not prompt or len(prompt) > self.MAX_INPUT_BYTES:
            raise ValueError(f"Combined UTF-8 prompt must be 1..{self.MAX_INPUT_BYTES} bytes.")
        self._load()
        assert self._lib is not None and self._model is not None and self._info is not None
        prompt_ids = self._encode(prompt)
        effective_context = min(self._info.n_ctx, self.context_limit or self._info.n_ctx)
        if len(prompt_ids) + self.max_tokens > effective_context:
            raise ValueError(
                "Prompt plus max_tokens exceeds the configured/model context window; "
                "the provider does not silently truncate prompts."
            )

        context = ctypes.c_void_p()
        options = _ContextOptions(self.threads, 0, self.max_context_bytes)
        status = self._lib.ollm_context_new(
            self._model, ctypes.byref(options), ctypes.byref(context)
        )
        self._check(self._lib, status, "context creation")
        if not context:
            raise RuntimeError("offline-llm-cpp returned a null context handle.")
        generated: list[int] = []
        try:
            logits = (ctypes.c_float * self._info.vocab)()
            for token in prompt_ids:
                self._check(
                    self._lib, self._lib.ollm_decode_step(context, token, logits), "prompt decode"
                )
            for index in range(self.max_tokens):
                if not all(math.isfinite(float(logits[i])) for i in range(self._info.vocab)):
                    raise RuntimeError("Native inference returned non-finite logits.")
                best = max(range(self._info.vocab), key=lambda i: logits[i])
                generated.append(best)
                if index + 1 < self.max_tokens:
                    self._check(
                        self._lib, self._lib.ollm_decode_step(context, best, logits),
                        "generation decode"
                    )
            return self._decode(generated)
        finally:
            self._lib.ollm_context_free(context)

    def close(self) -> None:
        """Release the model; safe to call repeatedly."""
        if self._model is not None and self._lib is not None:
            self._lib.ollm_model_free(self._model)
        self._model = None
        self._info = None
        self._lib = None

    def __enter__(self) -> "OfflineCppProvider":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
