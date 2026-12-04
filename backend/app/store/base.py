"""The storage interface every backend implements (in-memory now, Neo4j next).

The engine only talks to this interface, so the graph database can be swapped without touching
the resolution logic, and tests run in milliseconds without a database.

Contract: methods return *copies*. Changing a returned object does nothing until it is passed
back through an `update_*` method, which is exactly how a real database behaves.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterable

from app.models import Conflict, Edge, EdgeType, Entity, Fact, FactStatus, ResolutionLog, Source


class MemoryStore(ABC):
    @abstractmethod
    def reset(self) -> None:
        """Delete everything (used by demo reset and tests)."""

    # --- entities ---
    @abstractmethod
    def add_entity(self, entity: Entity) -> Entity: ...

    @abstractmethod
    def update_entity(self, entity: Entity) -> Entity: ...

    @abstractmethod
    def get_entity(self, entity_id: str) -> Entity | None: ...

    @abstractmethod
    def find_entity(self, name: str) -> Entity | None:
        """Find by canonical name or alias (caller passes an already-normalized name)."""

    @abstractmethod
    def list_entities(self) -> list[Entity]: ...

    # --- sources ---
    @abstractmethod
    def add_source(self, source: Source) -> Source:
        """Store a source and assign its short id ("S1", "S2", ...)."""

    @abstractmethod
    def get_source(self, source_id: str) -> Source | None: ...

    @abstractmethod
    def list_sources(self) -> list[Source]:
        """All sources, oldest first (the naive-RAG baseline reads their raw text)."""

    # --- facts ---
    @abstractmethod
    def add_fact(self, fact: Fact) -> Fact:
        """Store a fact and assign its short id ("F1", "F2", ...)."""

    @abstractmethod
    def update_fact(self, fact: Fact) -> Fact: ...

    @abstractmethod
    def get_fact(self, fact_id: str) -> Fact | None:
        """Look up by full id or short id ("F12")."""

    @abstractmethod
    def find_facts(
        self,
        subject_id: str | None = None,
        predicate: str | None = None,
        statuses: Iterable[FactStatus] | None = None,
    ) -> list[Fact]:
        """Facts matching all given filters, oldest recorded first."""

    # --- fact-to-fact edges ---
    @abstractmethod
    def add_edge(self, edge: Edge) -> Edge: ...

    @abstractmethod
    def get_edges(
        self,
        edge_type: EdgeType | None = None,
        from_id: str | None = None,
        to_id: str | None = None,
    ) -> list[Edge]: ...

    # --- conflict inbox ---
    @abstractmethod
    def add_conflict(self, conflict: Conflict) -> Conflict:
        """Store a conflict and assign its short id ("C1", ...)."""

    @abstractmethod
    def update_conflict(self, conflict: Conflict) -> Conflict: ...

    @abstractmethod
    def get_conflict(self, conflict_id: str) -> Conflict | None:
        """Look up by full id or short id ("C3")."""

    @abstractmethod
    def list_conflicts(self, open_only: bool = True) -> list[Conflict]: ...

    # --- decision trace ---
    @abstractmethod
    def add_log(self, entry: ResolutionLog) -> ResolutionLog: ...

    @abstractmethod
    def list_log(self) -> list[ResolutionLog]: ...
