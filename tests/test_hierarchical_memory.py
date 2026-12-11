"""Tests for the optional first-party hierarchical memory bridge."""

from dataclasses import dataclass

import pytest

from body_of_secrets.brain import Engine
from body_of_secrets.brain.providers import CallableProvider
from body_of_secrets.memory.hierarchical import HierarchicalMemoryAdapter


@dataclass
class FakeAtom:
    atom_id: str
    content: str
    modality: str = "text"
    confidence: float = 0.8
    source_session: str | None = "session-1"


@dataclass
class FakeResult:
    atoms: list[FakeAtom]


class FakeMemoryAgent:
    def __init__(self):
        self.writes = []
        self.queries = []

    def on_memory_write(self, experience, *, source_session=None, modality="text"):
        self.writes.append((experience, source_session, modality))
        return [FakeAtom("atom-1", "The local engine is offline-first.", modality, 0.9, source_session)]

    def memory_search(self, query, *, budget=256):
        self.queries.append((query, budget))
        return FakeResult([
            FakeAtom("atom-1", "The local engine is offline-first.", confidence=0.9)
        ])

    def close(self):
        self.closed = True


def _answer(system, user):
    return "A test answer.\n\nTRUTH_STATUS: UNKNOWN"


def test_adapter_writes_and_returns_source_ids():
    agent = FakeMemoryAgent()
    adapter = HierarchicalMemoryAdapter(agent)

    ids = adapter.write("The local engine is offline-first.", source_session="s1")

    assert ids == ["atom-1"]
    assert agent.writes[0][1:] == ("s1", "text")


def test_adapter_formats_memory_as_unverified_retrieval_context():
    adapter = HierarchicalMemoryAdapter(FakeMemoryAgent())

    result = adapter.search("local engine", budget=64)

    assert "UNVERIFIED HIERARCHICAL MEMORY" in result.text
    assert "The local engine is offline-first." in result.text
    assert result.sources == ["hierarchical-memory:atom-1"]


def test_engine_uses_memory_only_when_explicitly_requested():
    agent = FakeMemoryAgent()
    adapter = HierarchicalMemoryAdapter(agent)
    calls = []
    provider = CallableProvider(
        lambda system, user: calls.append(user) or _answer(system, user)
    )
    engine = Engine(provider=provider, hierarchical_memory=adapter)

    engine.ask("What is the local engine?", mode="HYBRID")
    assert agent.queries == []
    assert "UNVERIFIED HIERARCHICAL MEMORY" not in calls[-1]

    answer = engine.ask(
        "What is the local engine?",
        mode="HYBRID",
        use_hierarchical_memory=True,
        memory_budget=64,
    )

    assert agent.queries == [("What is the local engine?", 64)]
    assert "UNVERIFIED HIERARCHICAL MEMORY" in calls[-1]
    assert answer.sources == ["hierarchical-memory:atom-1"]


def test_archive_mode_rejects_hierarchical_memory():
    engine = Engine(hierarchical_memory=HierarchicalMemoryAdapter(FakeMemoryAgent()))

    with pytest.raises(ValueError, match="document-only"):
        engine.ask(
            "What is remembered?",
            mode="ARCHIVE",
            use_hierarchical_memory=True,
        )


def test_requested_memory_without_adapter_fails_clearly():
    engine = Engine()

    with pytest.raises(RuntimeError, match="no adapter"):
        engine.ask(
            "What is remembered?",
            mode="HYBRID",
            use_hierarchical_memory=True,
        )
