"""Optional adapter for the first-party hierarchical memory project.

Upstream: https://github.com/ljrseals-dev/hierarchical-memory-agent
Pinned source revision: c5dfa1e798625064bdea9669424058e28a472bbb

The adapter is opt-in. It does not replace the core associative Memory store
or the provenance-bearing Archive, and it never loads the optional package
unless explicitly requested.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class HierarchicalMemoryHit:
    atom_id: str
    content: str
    modality: str
    confidence: float
    source_session: str | None


@dataclass(frozen=True)
class HierarchicalMemoryContext:
    text: str
    hits: tuple[HierarchicalMemoryHit, ...]

    @property
    def sources(self) -> list[str]:
        return [f"hierarchical-memory:{hit.atom_id}" for hit in self.hits]


class HierarchicalMemoryAdapter:
    """Narrow adapter around the optional senses-memory MemoryAgent.

    Construct with an injected agent for tests, or use from_install() after
    installing the pinned first-party package. Retrieval is explicit; callers
    decide when to add its output to a reasoning context.
    """

    def __init__(self, agent: Any):
        if not callable(getattr(agent, "memory_search", None)):
            raise TypeError("agent must provide memory_search(query, budget=...)")
        if not callable(getattr(agent, "on_memory_write", None)):
            raise TypeError("agent must provide on_memory_write(experience, ...)")
        self._agent = agent

    @classmethod
    def from_install(
        cls,
        db_path: str = "data/hierarchical_memory.db",
        *,
        max_levels: int = 3,
        default_budget: int = 256,
    ) -> "HierarchicalMemoryAdapter":
        try:
            from senses_memory.agent import MemoryAgent
        except ImportError as exc:
            raise RuntimeError(
                "Hierarchical memory is optional. Install the pinned "
                "ljrseals-dev/hierarchical-memory-agent package; see "
                "docs/INTEGRATION-HIERARCHICAL-MEMORY.md."
            ) from exc
        db_file = Path(db_path).expanduser()
        if str(db_file) != ":memory:":
            db_file.parent.mkdir(parents=True, exist_ok=True)
        return cls(
            MemoryAgent(
                db_path=str(db_file),
                max_levels=max_levels,
                default_budget=default_budget,
            )
        )

    def write(
        self,
        experience: str | list[str],
        *,
        source_session: str | None = None,
        modality: str = "text",
    ) -> list[str]:
        atoms = self._agent.on_memory_write(
            experience,
            source_session=source_session,
            modality=modality,
        )
        return [str(atom.atom_id) for atom in atoms]

    def search(self, query: str, *, budget: int = 256) -> HierarchicalMemoryContext:
        if not isinstance(query, str) or not query.strip():
            raise ValueError("query must be a non-empty string")
        if not isinstance(budget, int) or isinstance(budget, bool) or budget < 1:
            raise ValueError("budget must be a positive integer")

        result = self._agent.memory_search(query, budget=budget)
        hits = tuple(
            HierarchicalMemoryHit(
                atom_id=str(atom.atom_id),
                content=str(atom.content),
                modality=str(getattr(atom, "modality", "unknown")),
                confidence=float(getattr(atom, "confidence", 1.0)),
                source_session=getattr(atom, "source_session", None),
            )
            for atom in result.atoms
        )
        if not hits:
            return HierarchicalMemoryContext(text="", hits=())

        lines = [
            "[UNVERIFIED HIERARCHICAL MEMORY — retrieval aid only; "
            "not independently verified archive evidence]"
        ]
        for hit in hits:
            provenance = (
                f"; session={hit.source_session}" if hit.source_session else ""
            )
            lines.append(
                f"- [{hit.modality}; confidence={hit.confidence:.3f}"
                f"{provenance}; atom={hit.atom_id}] {hit.content}"
            )
        return HierarchicalMemoryContext(text="\n".join(lines), hits=hits)

    def close(self) -> None:
        close = getattr(self._agent, "close", None)
        if callable(close):
            close()
