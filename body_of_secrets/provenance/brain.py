"""Explicit bridge from provider-backed Brain answers to the provenance ledger.

This module records hashes and provider metadata only. It never stores prompts or
answer text, treats generated labels as truth, or writes to Memory/Archive.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from .ledger import LedgerRecord, ProvenanceLedger


def _text_digest(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"{label} must be a string")
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def record_provider_answer(
    ledger: ProvenanceLedger,
    answer: Any,
    provider: Any,
    *,
    actor: str = "brain",
    config_sha256: str | None = None,
) -> LedgerRecord:
    """Explicitly append metadata for one provider-backed answer.

    The caller controls when persistence occurs. The question and answer are
    represented only by SHA-256 digests; their raw text is never copied to the
    ledger. Provider output is always recorded with UNKNOWN truth status and
    NOT_APPROVED approval state, regardless of labels in generated content.
    """
    if not isinstance(ledger, ProvenanceLedger):
        raise TypeError("ledger must be a ProvenanceLedger")
    if provider is None:
        raise ValueError("provider is required for provider-answer provenance")
    question_digest = _text_digest(getattr(answer, "question", None), "answer.question")
    answer_digest = _text_digest(getattr(answer, "answer", None), "answer.answer")

    answer_provider = getattr(answer, "provider_provenance", None)
    provider_metadata = (
        answer_provider
        if isinstance(answer_provider, Mapping)
        else getattr(provider, "artifact_provenance", {})
    )
    if not isinstance(provider_metadata, Mapping):
        raise TypeError("provider provenance must be a mapping")

    declared_status = getattr(answer, "provider_declared_truth_status", None)
    mode = getattr(answer, "mode", None)
    details = {
        "mode": mode if isinstance(mode, str) else None,
        "question_sha256": question_digest,
        "answer_sha256": answer_digest,
        "truth_status": "UNKNOWN",
        "provider_declared_truth_status": (
            declared_status if isinstance(declared_status, str) else None
        ),
    }
    return ledger.append(
        {
            "event_type": "inference.completed",
            "actor": actor,
            "details": details,
            "provider_provenance": dict(provider_metadata),
            "config_sha256": config_sha256,
            "evidence_refs": [],
            "lifecycle_state": "CANDIDATE",
            "approval_state": "NOT_APPROVED",
        }
    )
