"""GET /health and GET /log (the resolution decision trace)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from app.routes.deps import EmbedderDep, MeshDep
from app.views import Lookup, log_view

router = APIRouter(tags=["system"])


@router.get("/")
def root() -> dict[str, str]:
    return {"name": "MemoryMesh API", "docs": "/docs", "health": "/health"}


@router.get("/health")
def health(mesh: MeshDep, embedder: EmbedderDep) -> dict[str, Any]:
    """Cheap: no database round trip, so uptime checks stay fast."""
    llm = mesh.llm
    return {
        "status": "ok",
        "store": type(mesh.store).__name__,
        "namespace": getattr(mesh.store, "namespace", None),
        "llm": getattr(llm, "model", None) if llm else None,
        "llm_judge": mesh.judge is not None,
        "embedder": embedder.name,
    }


@router.get("/log")
def resolution_log(
    mesh: MeshDep, limit: Annotated[int, Query(ge=1, le=2000)] = 200
) -> list[dict[str, Any]]:
    """Newest decisions first: every NEW/DUPLICATE/SUPERSEDE/... with its reason."""
    lk = Lookup(mesh.store)
    entries = mesh.store.list_log()[-limit:]
    return [log_view(e, lk) for e in reversed(entries)]
