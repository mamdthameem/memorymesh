"""The Conflict Inbox: GET /conflicts, POST /conflicts/{id}/resolve."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.routes.deps import LockDep, MeshDep
from app.views import Lookup, conflict_view, fact_view

router = APIRouter(tags=["conflicts"])


class ResolveRequest(BaseModel):
    # The fact to keep (id or short id like "F7"); null means "both are true" (coexist)
    winner_fact_id: str | None = None


@router.get("/conflicts")
def list_conflicts(mesh: MeshDep, include_resolved: bool = False) -> list[dict[str, Any]]:
    lk = Lookup(mesh.store)
    return [conflict_view(c, lk) for c in mesh.store.list_conflicts(open_only=not include_resolved)]


@router.post("/conflicts/{conflict_id}/resolve")
def resolve_conflict(
    conflict_id: str, req: ResolveRequest, mesh: MeshDep, lock: LockDep
) -> dict[str, Any]:
    with lock:
        try:
            result = mesh.resolve_conflict(conflict_id, req.winner_fact_id)
        except KeyError as exc:
            raise HTTPException(404, str(exc).strip("'\"")) from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc
        lk = Lookup(mesh.store)
        return {
            "conflict": conflict_view(result.conflict, lk),
            "flagged": [fact_view(f, lk) for f in result.flagged],
        }
