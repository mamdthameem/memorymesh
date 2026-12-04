"""Facts, provenance and timelines: GET /facts, /facts/{id}, /entities, /entities/{id}/timeline."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query

from app.models import Edge, EdgeType, Fact, FactStatus, as_utc
from app.normalize import contexts_overlap
from app.routes.deps import MeshDep, find_entity_or_404, parse_context
from app.temporal import is_valid_at
from app.views import Lookup, conflict_view, fact_view, log_view, source_view

router = APIRouter(tags=["facts"])

_EARLIEST = datetime.min.replace(tzinfo=UTC)

# How each relationship reads from either end, for the fact drawer
_OUTGOING = {
    EdgeType.SUPERSEDES: "supersedes",
    EdgeType.REFINES: "refines",
    EdgeType.CONFLICTS_WITH: "conflicts with",
    EdgeType.DEPENDS_ON: "depends on",
}
_INCOMING = {
    EdgeType.SUPERSEDES: "superseded by",
    EdgeType.REFINES: "refined by",
    EdgeType.CONFLICTS_WITH: "conflicts with",
    EdgeType.DEPENDS_ON: "needed by",
}


def _by_time(fact: Fact) -> tuple:
    return (fact.valid_from or _EARLIEST, fact.recorded_at)


@router.get("/facts")
def list_facts(
    mesh: MeshDep,
    entity: str | None = None,
    predicate: str | None = None,
    status: Annotated[list[FactStatus] | None, Query()] = None,  # repeatable: ?status=a&status=b
    as_of: datetime | None = None,
    context: Annotated[list[str] | None, Query()] = None,  # repeatable: ?context=env=prod
) -> list[dict[str, Any]]:
    subject_id = find_entity_or_404(mesh, entity).id if entity else None
    pred = mesh.registry.canonical(predicate) if predicate else None
    wanted = parse_context(context or [])
    facts = mesh.store.find_facts(subject_id=subject_id, predicate=pred, statuses=status)
    if as_of is not None:
        facts = [f for f in facts if is_valid_at(f, as_utc(as_of))]
    if wanted:
        facts = [f for f in facts if contexts_overlap(f.context, wanted)]
    lk = Lookup(mesh.store)
    return [fact_view(f, lk) for f in facts]


@router.get("/facts/{fact_id}")
def fact_detail(fact_id: str, mesh: MeshDep) -> dict[str, Any]:
    """Everything the fact drawer shows: provenance, history, relations, decisions, conflicts."""
    fact = mesh.store.get_fact(fact_id)
    if fact is None:
        raise HTTPException(404, f"unknown fact '{fact_id}'")
    lk = Lookup(mesh.store)

    def relation(edge: Edge, other_id: str, words: dict[EdgeType, str]) -> dict[str, Any]:
        other = lk.fact(other_id)
        return {
            "type": edge.type,
            "label": words[edge.type],
            "fact": fact_view(other, lk) if other else None,
        }

    versions = mesh.store.find_facts(subject_id=fact.subject_id, predicate=fact.predicate)
    return {
        "fact": fact_view(fact, lk),
        "sources": [source_view(s) for s in (lk.source(i) for i in fact.source_ids) if s],
        "history": [fact_view(f, lk) for f in sorted(versions, key=_by_time)],
        "relations": [
            *(relation(e, e.to_id, _OUTGOING) for e in mesh.store.get_edges(from_id=fact.id)),
            *(relation(e, e.from_id, _INCOMING) for e in mesh.store.get_edges(to_id=fact.id)),
        ],
        "log": [
            log_view(e, lk)
            for e in mesh.store.list_log()
            if fact.id in (e.new_fact_id, e.candidate_fact_id)
        ],
        "conflicts": [
            conflict_view(c, lk)
            for c in mesh.store.list_conflicts(open_only=False)
            if fact.id in c.fact_ids
        ],
    }


@router.get("/entities")
def list_entities(mesh: MeshDep) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for fact in mesh.store.find_facts():
        counts[fact.subject_id] = counts.get(fact.subject_id, 0) + 1
    return [
        {**e.model_dump(mode="json"), "fact_count": counts.get(e.id, 0)}
        for e in mesh.store.list_entities()
    ]


@router.get("/entities/{entity}/timeline")
def entity_timeline(entity: str, mesh: MeshDep) -> dict[str, Any]:
    """Every version of every property of one entity, oldest first."""
    found = find_entity_or_404(mesh, entity)
    lk = Lookup(mesh.store)
    by_predicate: dict[str, list[Fact]] = {}
    for fact in mesh.store.find_facts(subject_id=found.id):
        by_predicate.setdefault(fact.predicate, []).append(fact)
    return {
        "entity": found.model_dump(mode="json"),
        "predicates": [
            {"predicate": p, "versions": [fact_view(f, lk) for f in sorted(fs, key=_by_time)]}
            for p, fs in sorted(by_predicate.items())
        ],
    }
