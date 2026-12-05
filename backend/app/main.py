"""FastAPI application. Run locally from backend/:  uvicorn app.main:app --reload

The engine (store + LLM + judge) and the embedding model are created once at startup and
shared by all requests; writes are serialized with a lock (see routes/deps.py).
"""

from __future__ import annotations

import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings, get_settings
from app.embeddings import Embedder, create_embedder
from app.pipeline import MemoryMesh, create_mesh
from app.routes import ALL_ROUTERS


def create_app(
    mesh: MemoryMesh | None = None,
    embedder: Embedder | None = None,
    settings: Settings | None = None,
) -> FastAPI:
    """Tests pass an in-memory mesh and a lexical embedder; production builds the real ones."""
    s = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.mesh = mesh or create_mesh(s)
        app.state.embedder = embedder or create_embedder(s)
        app.state.write_lock = threading.Lock()
        yield
        close = getattr(app.state.mesh.store, "close", None)
        if mesh is None and callable(close):
            close()

    app = FastAPI(
        title="MemoryMesh API",
        description="Conflict-aware long-term memory for AI agents (SNH'26, SNH-AI-03).",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
        allow_origin_regex=s.cors_origin_regex or None,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    for router in ALL_ROUTERS:
        app.include_router(router)
    return app


app = create_app()
