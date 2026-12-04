"""Shared FastAPI dependencies: the engine instance and the write lock live on app.state."""

from __future__ import annotations

import threading
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.embeddings import Embedder
from app.models import Entity
from app.normalize import normalize_entity_name
from app.pipeline import MemoryMesh


def get_mesh(request: Request) -> MemoryMesh:
    return request.app.state.mesh


def get_write_lock(request: Request) -> threading.Lock:
    # Writes are serialized: two demo clicks at once must not interleave half-done ingests
    return request.app.state.write_lock


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


MeshDep = Annotated[MemoryMesh, Depends(get_mesh)]
LockDep = Annotated[threading.Lock, Depends(get_write_lock)]
EmbedderDep = Annotated[Embedder, Depends(get_embedder)]


def find_entity_or_404(mesh: MemoryMesh, key: str) -> Entity:
    """Accept an entity id or a (loosely written) name like 'Prod Server 01'."""
    entity = mesh.store.get_entity(key) or mesh.store.find_entity(normalize_entity_name(key))
    if entity is None:
        raise HTTPException(404, f"unknown entity '{key}'")
    return entity


def parse_context(pairs: list[str]) -> dict[str, str] | None:
    """['env=prod', 'region:eu'] -> {'env': 'prod', 'region': 'eu'}"""
    context: dict[str, str] = {}
    for pair in pairs:
        key, sep, value = pair.replace(":", "=", 1).partition("=")
        if not sep or not key.strip() or not value.strip():
            raise HTTPException(422, f"context must look like key=value, got '{pair}'")
        context[key.strip()] = value.strip()
    return context or None
