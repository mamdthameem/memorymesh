"""Dependency propagation (pipeline step 6, see docs/architecture.md).

Facts can depend on other facts: "billing-lib v2 works on prod-server-01" depends on
"prod-server-01 runs Python 3.10". When a fact stops being current (superseded or rejected),
everything that depends on it might now be wrong. We walk DEPENDS_ON edges backwards with a
breadth-first search, mark live dependents `needs_review`, lower their confidence (more for
closer facts), and record the chain of reasons so the UI can explain *why*.
"""

from __future__ import annotations

from collections import deque

from app.config import THRESHOLDS, Thresholds
from app.models import EdgeType, Fact, FactStatus
from app.provenance import decay
from app.store.base import MemoryStore

# Conflicted facts are already waiting for a human in the Conflict Inbox; we leave them as they are.
_FLAGGABLE = frozenset({FactStatus.ACTIVE, FactStatus.NEEDS_REVIEW})


def propagate_change(store: MemoryStore, changed: Fact, th: Thresholds = THRESHOLDS) -> list[Fact]:
    """Flag everything that (transitively) depends on `changed`. Returns the flagged facts."""
    flagged: list[Fact] = []
    visited = {changed.id}
    root = f"{changed.short_id}: {changed.status_reason or changed.status.value}"
    # Each queue item: (fact id, hops from the changed fact, short ids from root to this fact)
    queue: deque[tuple[str, int, list[str]]] = deque([(changed.id, 0, [changed.short_id])])

    while queue:
        fact_id, hops, path = queue.popleft()
        if hops >= th.dependency_max_depth:
            continue
        for edge in store.get_edges(edge_type=EdgeType.DEPENDS_ON, to_id=fact_id):
            if edge.from_id in visited:
                continue  # protects against cycles (A depends on B depends on A)
            visited.add(edge.from_id)
            dependent = store.get_fact(edge.from_id)
            if dependent is None:
                continue
            if dependent.status in _FLAGGABLE:
                chain = " → ".join(reversed(path))  # e.g. "F2 → F1": nearest dependency first
                dependent.status = FactStatus.NEEDS_REVIEW
                dependent.confidence = decay(dependent.confidence, hops + 1, th)
                dependent.status_reason = f"Depends on {chain}, which changed. {root}"
                flagged.append(store.update_fact(dependent))
            queue.append((dependent.id, hops + 1, [*path, dependent.short_id]))
    return flagged
