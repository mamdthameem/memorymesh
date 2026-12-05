"""GET /graph: the memory graph in Cytoscape.js element format, evaluated "as of" a date.

Every fact is returned with `valid_at`: whether it was true at the chosen moment. The UI fades
facts that were not valid then, which is what the timeline slider animates.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter

from app.models import FactStatus, as_utc, utcnow
from app.routes.deps import MeshDep
from app.temporal import is_valid_at

router = APIRouter(tags=["graph"])


@router.get("/graph")
def graph(
    mesh: MeshDep, as_of: datetime | None = None, include_rejected: bool = True
) -> dict[str, Any]:
    at = as_utc(as_of) if as_of else utcnow()
    entities = mesh.store.list_entities()
    facts = [
        f for f in mesh.store.find_facts() if include_rejected or f.status != FactStatus.REJECTED
    ]
    fact_ids = {f.id for f in facts}

    nodes: list[dict[str, Any]] = [
        {"data": {"id": e.id, "kind": "entity", "label": e.name, "entity_type": e.type}}
        for e in entities
    ]
    edges: list[dict[str, Any]] = []
    for f in facts:
        nodes.append(
            {
                "data": {
                    "id": f.id,
                    "kind": "fact",
                    "short_id": f.short_id,
                    "label": f"{f.short_id} · {f.predicate}\n{f.object}",
                    "predicate": f.predicate,
                    "object": f.object,
                    "context": f.context,  # e.g. {"env": "prod"}: shown on the node
                    "status": f.status,
                    "confidence": round(f.confidence, 2),
                    "valid_at": is_valid_at(f, at),
                    # the window itself, so the UI's timeline slider can re-check validity
                    # for any date without another request
                    "valid_from": f.valid_from.isoformat() if f.valid_from else None,
                    "valid_to": f.valid_to.isoformat() if f.valid_to else None,
                    "subject_id": f.subject_id,
                }
            }
        )
        edges.append(
            {
                "data": {
                    "id": f"has-{f.id}",
                    "source": f.subject_id,
                    "target": f.id,
                    "type": "HAS_FACT",
                }
            }
        )
        if f.object_entity_id:
            edges.append(
                {
                    "data": {
                        "id": f"obj-{f.id}",
                        "source": f.id,
                        "target": f.object_entity_id,
                        "type": "HAS_OBJECT",
                    }
                }
            )
    for i, e in enumerate(mesh.store.get_edges()):
        if e.from_id in fact_ids and e.to_id in fact_ids:
            edges.append(
                {"data": {"id": f"rel-{i}", "source": e.from_id, "target": e.to_id, "type": e.type}}
            )

    moments = [d for f in facts for d in (f.valid_from, f.valid_to) if d is not None]
    return {
        "as_of": at,
        "range": {"min": min(moments), "max": max(moments)} if moments else None,
        "nodes": nodes,
        "edges": edges,
    }
