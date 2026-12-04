"""In-memory MemoryStore: plain dicts. Used by tests, and as a fallback when Neo4j is down."""

from __future__ import annotations

from collections.abc import Iterable
from typing import TypeVar

from pydantic import BaseModel

from app.models import Conflict, Edge, EdgeType, Entity, Fact, FactStatus, ResolutionLog, Source
from app.store.base import MemoryStore

M = TypeVar("M", bound=BaseModel)


def _copy(model: M) -> M:
    # Deep copies keep callers from mutating stored state behind the store's back.
    return model.model_copy(deep=True)


class InMemoryStore(MemoryStore):
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self._entities: dict[str, Entity] = {}
        self._sources: dict[str, Source] = {}
        self._facts: dict[str, Fact] = {}  # dicts keep insertion order = recorded order
        self._edges: list[Edge] = []
        self._conflicts: dict[str, Conflict] = {}
        self._log: list[ResolutionLog] = []

    # --- entities ---
    def add_entity(self, entity: Entity) -> Entity:
        self._entities[entity.id] = _copy(entity)
        return _copy(entity)

    def update_entity(self, entity: Entity) -> Entity:
        if entity.id not in self._entities:
            raise KeyError(f"unknown entity {entity.id}")
        return self.add_entity(entity)

    def get_entity(self, entity_id: str) -> Entity | None:
        entity = self._entities.get(entity_id)
        return _copy(entity) if entity else None

    def find_entity(self, name: str) -> Entity | None:
        for entity in self._entities.values():
            if entity.name == name or name in entity.aliases:
                return _copy(entity)
        return None

    def list_entities(self) -> list[Entity]:
        return [_copy(e) for e in self._entities.values()]

    # --- sources ---
    def add_source(self, source: Source) -> Source:
        source = _copy(source)
        source.short_id = f"S{len(self._sources) + 1}"
        self._sources[source.id] = source
        return _copy(source)

    def get_source(self, source_id: str) -> Source | None:
        source = self._sources.get(source_id)
        return _copy(source) if source else None

    def list_sources(self) -> list[Source]:
        return [_copy(s) for s in self._sources.values()]

    # --- facts ---
    def add_fact(self, fact: Fact) -> Fact:
        fact = _copy(fact)
        fact.short_id = f"F{len(self._facts) + 1}"
        self._facts[fact.id] = fact
        return _copy(fact)

    def update_fact(self, fact: Fact) -> Fact:
        if fact.id not in self._facts:
            raise KeyError(f"unknown fact {fact.id}")
        self._facts[fact.id] = _copy(fact)
        return _copy(fact)

    def get_fact(self, fact_id: str) -> Fact | None:
        fact = self._facts.get(fact_id)
        if fact is None:
            fact = next((f for f in self._facts.values() if f.short_id == fact_id), None)
        return _copy(fact) if fact else None

    def find_facts(
        self,
        subject_id: str | None = None,
        predicate: str | None = None,
        statuses: Iterable[FactStatus] | None = None,
    ) -> list[Fact]:
        wanted = set(statuses) if statuses is not None else None
        return [
            _copy(f)
            for f in self._facts.values()
            if (subject_id is None or f.subject_id == subject_id)
            and (predicate is None or f.predicate == predicate)
            and (wanted is None or f.status in wanted)
        ]

    # --- edges ---
    def add_edge(self, edge: Edge) -> Edge:
        self._edges.append(_copy(edge))
        return _copy(edge)

    def get_edges(
        self,
        edge_type: EdgeType | None = None,
        from_id: str | None = None,
        to_id: str | None = None,
    ) -> list[Edge]:
        return [
            _copy(e)
            for e in self._edges
            if (edge_type is None or e.type == edge_type)
            and (from_id is None or e.from_id == from_id)
            and (to_id is None or e.to_id == to_id)
        ]

    # --- conflicts ---
    def add_conflict(self, conflict: Conflict) -> Conflict:
        conflict = _copy(conflict)
        conflict.short_id = f"C{len(self._conflicts) + 1}"
        self._conflicts[conflict.id] = conflict
        return _copy(conflict)

    def update_conflict(self, conflict: Conflict) -> Conflict:
        if conflict.id not in self._conflicts:
            raise KeyError(f"unknown conflict {conflict.id}")
        self._conflicts[conflict.id] = _copy(conflict)
        return _copy(conflict)

    def get_conflict(self, conflict_id: str) -> Conflict | None:
        conflict = self._conflicts.get(conflict_id)
        if conflict is None:
            conflict = next(
                (c for c in self._conflicts.values() if c.short_id == conflict_id), None
            )
        return _copy(conflict) if conflict else None

    def list_conflicts(self, open_only: bool = True) -> list[Conflict]:
        return [
            _copy(c) for c in self._conflicts.values() if not open_only or c.resolved_at is None
        ]

    # --- log ---
    def add_log(self, entry: ResolutionLog) -> ResolutionLog:
        self._log.append(_copy(entry))
        return _copy(entry)

    def list_log(self) -> list[ResolutionLog]:
        return [_copy(e) for e in self._log]
