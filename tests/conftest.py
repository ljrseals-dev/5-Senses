from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

from body_of_secrets.scan.models import ScanRecord


class _TestCleanScanner:
    """Deterministic clean verdict for unit tests; never used by production code."""

    def scan(self, path: Path, declared_ext: str) -> ScanRecord:
        data = Path(path).read_bytes()
        return ScanRecord(
            sha256=hashlib.sha256(data).hexdigest(),
            scanner="pytest-fixture",
            engine_version="test-engine",
            sig_version="test-signatures",
            sig_age_hours=0.0,
            verdict="clean",
            detail="synthetic clean verdict for an isolated unit test",
            magic_type="text/plain",
            declared_extension=declared_ext,
            scanned_at=datetime.now(timezone.utc).isoformat(),
        )


@pytest.fixture
def clean_scanner() -> _TestCleanScanner:
    return _TestCleanScanner()
