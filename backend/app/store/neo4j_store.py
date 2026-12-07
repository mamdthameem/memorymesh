"""Neo4j implementation of MemoryStore: the memory graph itself.

Graph layout (see also docs/architecture.md):

    (:Entity)-[:HAS_FACT]->(:Fact)-[:FROM_SOURCE]->(:Source)
    (:Fact)-[:HAS_OBJECT]->(:Entity)                   when the object is an entity
    (:Fact)-[:SUPERSEDES|REFINES|CONFLICTS_WITH|DEPENDS_ON]->(:Fact)
    (:Conflict)-[:INVOLVES]->(:Fact)
    (:ResolutionLog)  the decision trace         (:Counter)  short-id sequences

Every node carries an `ns` (namespace) property. Aura Free has a single database, so the demo
memory, eval runs and tests each live in their own namespace and can never wipe each other.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from enum import Enum
from typing import Any, TypeVar

from neo4j import Driver, Record, RoutingControl
from neo4j.time import DateTime as Neo4jDateTime
from pydantic import BaseModel

from app.models import Conflict, Edge, EdgeType, Entity, Fact, FactStatus, ResolutionLog, Source
from app.store.base import MemoryStore

M = TypeVar("M", bound=BaseModel)

# Neo4j properties cannot hold maps, so dict-valued fields are stored as JSON strings
_JSON_FIELDS = frozenset({"context"})
# Bookkeeping properties that exist on nodes but not on the Pydantic models
_INTERNAL_FIELDS = frozenset({"ns", "seq"})

# Atomically increments a per-namespace counter and binds it as `seq` (used for short ids
# like F12 and for stable ordering). The write lock on the counter node serializes increments.
_NEXT_SEQ = """
MERGE (counter:Counter {ns: $ns, name: $kind})
ON CREATE SET counter.value = 0
SET counter.value = counter.value + 1
WITH counter.value AS seq
"""

_SCHEMA = (
    "CREATE CONSTRAINT entity_id IF NOT EXISTS FOR (n:Entity) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT fact_id IF NOT EXISTS FOR (n:Fact) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT conflict_id IF NOT EXISTS FOR (n:Conflict) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT log_id IF NOT EXISTS FOR (n:ResolutionLog) REQUIRE n.id IS UNIQUE",
    # Candidate matching (step 3) looks facts up by subject + predicate: keep that fast
    "CREATE INDEX fact_subject_predicate IF NOT EXISTS "
    "FOR (n:Fact) ON (n.ns, n.subject_id, n.predicate)",
    "CREATE INDEX fact_short_id IF NOT EXISTS FOR (n:Fact) ON (n.ns, n.short_id)",
    "CREATE INDEX entity_name IF NOT EXISTS FOR (n:Entity) ON (n.ns, n.name)",
    "CREATE INDEX counter_name IF NOT EXISTS FOR (n:Counter) ON (n.ns, n.name)",
)


def _to_props(model: BaseModel) -> dict[str, Any]:
    """Pydantic model -> flat dict of Neo4j-storable values."""
    props: dict[str, Any] = {}
    for key, value in model.model_dump(mode="python").items():
        if isinstance(value, Enum):
            value = value.value
        elif key in _JSON_FIELDS:
            value = json.dumps(value, sort_keys=True)
        props[key] = value  # None values remove the property, which is what we want
    return props


def _from_props(cls: type[M], props: Any) -> M:
    """Neo4j node/relationship properties -> Pydantic model."""
    data: dict[str, Any] = {}
    for key, value in dict(props).items():
        if key in _INTERNAL_FIELDS:
            continue
        if isinstance(value, Neo4jDateTime):
            value = value.to_native()
        elif key in _JSON_FIELDS and isinstance(value, str):
            value = json.loads(value)
        data[key] = value
    return cls.model_validate(data)


class Neo4jStore(MemoryStore):
    _schema_ready: set[str] = set()  # databases already checked in this process

    def __init__(
        self,
        driver: Driver,
        database: str = "neo4j",
        namespace: str = "main",
        ensure_schema: bool = True,
    ) -> None:
        self._driver = driver
        self._db = database
        self._ns = namespace
        if ensure_schema and database not in Neo4jStore._schema_ready:
            for statement in _SCHEMA:
                self._run(statement)
            Neo4jStore._schema_ready.add(database)

    @property
    def namespace(self) -> str:
        return self._ns

    def close(self) -> None:
        self._driver.close()

    # ------------------------------------------------------------------ query helpers

    def _run(self, query: str, read: bool = False, **params: Any) -> list[Record]:
        records, _, _ = self._driver.execute_query(
            query,
            parameters_={"ns": self._ns, **params},
            database_=self._db,
            routing_=RoutingControl.READ if read else RoutingControl.WRITE,
        )
        return records

    def _one(self, cls: type[M], query: str, read: bool = False, **params: Any) -> M | None:
        records = self._run(query, read=read, **params)
        return _from_props(cls, records[0][0]) if records else None

    def _many(self, cls: type[M], query: str, **params: Any) -> list[M]:
        return [_from_props(cls, record[0]) for record in self._run(query, read=True, **params)]

    def reset(self) -> None:
        self._run("MATCH (n) WHERE n.ns = $ns DETACH DELETE n")

    # ------------------------------------------------------------------ entities

    def add_entity(self, entity: Entity) -> Entity:
        return self._one(
            Entity,
            "CREATE (e:Entity) SET e = $props, e.ns = $ns RETURN e",
            props=_to_props(entity),
        )

    def update_entity(self, entity: Entity) -> Entity:
        updated = self._one(
            Entity,
            "MATCH (e:Entity {id: $id, ns: $ns}) SET e = $props, e.ns = $ns RETURN e",
            id=entity.id,
            props=_to_props(entity),
        )
        if updated is None:
            raise KeyError(f"unknown entity {entity.id}")
        return updated

    def get_entity(self, entity_id: str) -> Entity | None:
        return self._one(
            Entity, "MATCH (e:Entity {id: $id, ns: $ns}) RETURN e", read=True, id=entity_id
        )

    def find_entity(self, name: str) -> Entity | None:
        return self._one(
            Entity,
            "MATCH (e:Entity {ns: $ns}) WHERE e.name = $name OR $name IN e.aliases "
            "RETURN e ORDER BY e.name LIMIT 1",
            read=True,
            name=name,
        )

    def list_entities(self) -> list[Entity]:
        return self._many(Entity, "MATCH (e:Entity {ns: $ns}) RETURN e ORDER BY e.name")

    # ------------------------------------------------------------------ sources

    def add_source(self, source: Source) -> Source:
        return self._one(
            Source,
            _NEXT_SEQ + "CREATE (s:Source) SET s = $props, s.ns = $ns, s.seq = seq, "
            "s.short_id = 'S' + toString(seq) RETURN s",
            kind="S",
            props=_to_props(source),
        )

    def get_source(self, source_id: str) -> Source | None:
        return self._one(
            Source, "MATCH (s:Source {id: $id, ns: $ns}) RETURN s", read=True, id=source_id
        )

    def list_sources(self) -> list[Source]:
        return self._many(Source, "MATCH (s:Source {ns: $ns}) RETURN s ORDER BY s.seq")

    # ------------------------------------------------------------------ facts

    # Links a fact to its subject, its sources and (optionally) its object entity.
    # Unit subqueries (no RETURN) never drop the outer row, even when they match nothing.
    _LINK_FACT = """
    CALL (f) { MATCH (e:Entity {id: f.subject_id, ns: $ns}) MERGE (e)-[:HAS_FACT]->(f) }
    CALL (f) { MATCH (s:Source {ns: $ns}) WHERE s.id IN f.source_ids MERGE (f)-[:FROM_SOURCE]->(s) }
    CALL (f) { MATCH (o:Entity {id: f.object_entity_id, ns: $ns}) MERGE (f)-[:HAS_OBJECT]->(o) }
    RETURN f
    """

    def add_fact(self, fact: Fact) -> Fact:
        return self._one(
            Fact,
            _NEXT_SEQ + "CREATE (f:Fact) SET f = $props, f.ns = $ns, f.seq = seq, "
            "f.short_id = 'F' + toString(seq) WITH f" + self._LINK_FACT,
            kind="F",
            props=_to_props(fact),
        )

    def update_fact(self, fact: Fact) -> Fact:
        updated = self._one(
            Fact,
            "MATCH (f:Fact {id: $id, ns: $ns}) SET f += $props WITH f" + self._LINK_FACT,
            id=fact.id,
            props=_to_props(fact),
        )
        if updated is None:
            raise KeyError(f"unknown fact {fact.id}")
        return updated

    def get_fact(self, fact_id: str) -> Fact | None:
        return self._one(
            Fact,
            "MATCH (f:Fact {ns: $ns}) WHERE f.id = $id OR f.short_id = $id RETURN f LIMIT 1",
            read=True,
            id=fact_id,
        )

    def find_facts(
        self,
        subject_id: str | None = None,
        predicate: str | None = None,
        statuses: Iterable[FactStatus] | None = None,
    ) -> list[Fact]:
        # Only add the filters that are actually used, so the composite index can be chosen
        conditions = ["f.ns = $ns"]
        if subject_id is not None:
            conditions.append("f.subject_id = $subject_id")
        if predicate is not None:
            conditions.append("f.predicate = $predicate")
        if statuses is not None:
            conditions.append("f.status IN $statuses")
        return self._many(
            Fact,
            f"MATCH (f:Fact) WHERE {' AND '.join(conditions)} RETURN f ORDER BY f.seq",
            subject_id=subject_id,
            predicate=predicate,
            statuses=[FactStatus(s).value for s in statuses] if statuses is not None else None,
        )

    # ------------------------------------------------------------------ edges

    def add_edge(self, edge: Edge) -> Edge:
        rel_type = EdgeType(edge.type).value  # validated enum value: safe to put in the query
        records = self._run(
            _NEXT_SEQ + "MATCH (a:Fact {id: $from_id, ns: $ns}), (b:Fact {id: $to_id, ns: $ns}) "
            f"CREATE (a)-[r:{rel_type} {{created_at: $created_at, seq: seq}}]->(b) RETURN r",
            kind="E",
            from_id=edge.from_id,
            to_id=edge.to_id,
            created_at=edge.created_at,
        )
        if not records:
            raise KeyError(f"edge endpoints not found: {edge.from_id} -> {edge.to_id}")
        return edge.model_copy(deep=True)

    def get_edges(
        self,
        edge_type: EdgeType | None = None,
        from_id: str | None = None,
        to_id: str | None = None,
    ) -> list[Edge]:
        types = [EdgeType(edge_type).value] if edge_type else [t.value for t in EdgeType]
        conditions = ["type(r) IN $types"]
        if from_id is not None:
            conditions.append("a.id = $from_id")
        if to_id is not None:
            conditions.append("b.id = $to_id")
        records = self._run(
            "MATCH (a:Fact {ns: $ns})-[r]->(b:Fact {ns: $ns}) "
            f"WHERE {' AND '.join(conditions)} "
            "RETURN type(r) AS type, a.id AS from_id, b.id AS to_id, r.created_at AS created_at "
            "ORDER BY r.seq",
            read=True,
            types=types,
            from_id=from_id,
            to_id=to_id,
        )
        return [_from_props(Edge, record) for record in records]

    # ------------------------------------------------------------------ conflicts

    def add_conflict(self, conflict: Conflict) -> Conflict:
        return self._one(
            Conflict,
            _NEXT_SEQ + "CREATE (c:Conflict) SET c = $props, c.ns = $ns, c.seq = seq, "
            "c.short_id = 'C' + toString(seq) WITH c "
            "CALL (c) { UNWIND c.fact_ids AS fid MATCH (f:Fact {id: fid, ns: $ns}) "
            "MERGE (c)-[:INVOLVES]->(f) } RETURN c",
            kind="C",
            props=_to_props(conflict),
        )

    def update_conflict(self, conflict: Conflict) -> Conflict:
        updated = self._one(
            Conflict,
            "MATCH (c:Conflict {id: $id, ns: $ns}) SET c += $props RETURN c",
            id=conflict.id,
            props=_to_props(conflict),
        )
        if updated is None:
            raise KeyError(f"unknown conflict {conflict.id}")
        return updated

    def get_conflict(self, conflict_id: str) -> Conflict | None:
        return self._one(
            Conflict,
            "MATCH (c:Conflict {ns: $ns}) WHERE c.id = $id OR c.short_id = $id RETURN c LIMIT 1",
            read=True,
            id=conflict_id,
        )

    def list_conflicts(self, open_only: bool = True) -> list[Conflict]:
        where = "WHERE c.resolved_at IS NULL " if open_only else ""
        return self._many(
            Conflict, f"MATCH (c:Conflict {{ns: $ns}}) {where}RETURN c ORDER BY c.seq"
        )

    # ------------------------------------------------------------------ decision trace

    def add_log(self, entry: ResolutionLog) -> ResolutionLog:
        return self._one(
            ResolutionLog,
            _NEXT_SEQ + "CREATE (l:ResolutionLog) SET l = $props, l.ns = $ns, l.seq = seq RETURN l",
            kind="L",
            props=_to_props(entry),
        )

    def list_log(self) -> list[ResolutionLog]:
        return self._many(
            ResolutionLog, "MATCH (l:ResolutionLog {ns: $ns}) RETURN l ORDER BY l.seq"
        )
