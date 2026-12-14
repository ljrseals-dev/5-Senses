# First-party hierarchical memory integration

Status: optional integration; not enabled by default.

## Source and provenance

This adapter integrates the first-party project
[ljrseals-dev/hierarchical-memory-agent](https://github.com/ljrseals-dev/hierarchical-memory-agent).

- Upstream repository: `https://github.com/ljrseals-dev/hierarchical-memory-agent`
- Pinned upstream revision: `c5dfa1e798625064bdea9669424058e28a472bbb`
- Upstream package: `senses-memory`
- Upstream license declared in its `pyproject.toml`: MIT
- Upstream runtime dependency declared there: `pyyaml>=6.0`
- Adapter in this repository: `body_of_secrets/memory/hierarchical.py`

The upstream project is installed separately and pinned to the reviewed commit.
It is not added to the default 5-Senses dependency set, and the adapter does not
import it until `from_install()` is explicitly called.

## Install the optional first-party component

In the 5-Senses environment:

```bash
python -m pip install "git+https://github.com/ljrseals-dev/hierarchical-memory-agent.git@c5dfa1e798625064bdea9669424058e28a472bbb"
```

This is an explicit network installation. Review the upstream source and its
license before running it in a sensitive environment. The command above pins
the source revision; it does not independently verify a release signature or
the transitive dependency artifacts.

## Use

```python
from body_of_secrets.brain import Engine
from body_of_secrets.memory.hierarchical import HierarchicalMemoryAdapter

memory = HierarchicalMemoryAdapter.from_install(
    db_path="data/hierarchical_memory.db",
    max_levels=3,
    default_budget=256,
)

# Supply the adapter explicitly. It does not replace body_of_secrets.memory.Memory.
engine = Engine(hierarchical_memory=memory)

# Writes are explicit.
memory.write(
    "The local inference runtime must work without network access.",
    source_session="engineering-session-001",
    modality="text",
)

# Retrieval is explicit per request.
answer = engine.ask(
    "What are the local runtime requirements?",
    mode="HYBRID",
    use_hierarchical_memory=True,
    memory_budget=256,
)
```

Call `memory.close()` when the application is finished with the adapter.

## Boundaries and parity rules

1. The existing `body_of_secrets.memory.Memory` key/value store remains unchanged.
2. The provenance-bearing `Archive` remains the source for strict `ARCHIVE` mode.
3. Hierarchical memory is a separate SQLite database. No automatic migration,
   copying, or deletion of existing memory/archive data occurs.
4. Retrieval is opt-in on each `Engine.ask` call. It is never injected by default.
5. `ARCHIVE` mode rejects hierarchical-memory retrieval because it is
   document-only.
6. Retrieved atoms are labelled **unverified memory context**. They are retrieval
   hints, not independently verified archive evidence and do not automatically
   become expert rules or truth-status claims.
7. The adapter preserves atom IDs as `hierarchical-memory:<atom_id>` source
   references and exposes modality, confidence, and source-session metadata.
8. The upstream implementation currently uses deterministic keyword partitioning
   and token-overlap relevance. It does not provide embedding-based semantic
   retrieval by default.
9. The upstream `MemoryAgent` persists atoms in SQLite and rebuilds its
   hierarchy in memory on startup; this integration does not claim durable,
   versioned hierarchy snapshots.
10. The default 5-Senses install remains offline-capable. Installing this optional
    component requires an explicit package installation step.

## Verification still required

The adapter tests use an injected fake agent, so they verify the 5-Senses
boundary without requiring the optional package or network. A separate
integration qualification must install the pinned upstream revision and test
real writes, restart/reload, retrieval, pin/forget behavior, malformed inputs,
SQLite recovery, and operation with network access disabled after installation.

No upstream performance, semantic-recall, or security certification is implied
by the adapter tests.
