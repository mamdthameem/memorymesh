"""POST /query: question -> answer with [F12] citations, the facts used, and warnings.

With `compare: true` the same question also goes to the naive-RAG baseline, so the UI can show
both answers side by side.
"""

from __future__ import annotations

from datetime import datetime
from time import perf_counter
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.baseline import NaiveRAG
from app.normalize import normalize_context
from app.retrieval import QueryResult, Retriever
from app.routes.deps import EmbedderDep, MeshDep
from app.views import Lookup, fact_view

router = APIRouter(tags=["query"])


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    as_of: datetime | None = None  # overrides any time words in the question
    context: dict[str, str] | None = None  # e.g. {"env": "staging"}; overrides detection
    compare: bool = False  # also answer with the naive-RAG baseline


def query_view(result: QueryResult, lk: Lookup) -> dict[str, Any]:
    p = result.parsed
    return {
        "question": p.question,
        "answer": result.answer,
        "answered_by": result.answered_by,
        "llm_error": result.llm_error or None,
        "as_of": result.at,
        "asked_about_now": p.as_of is None,
        "time_phrase": p.time_phrase,
        "context": p.context,
        "entities": [e.name for e in p.entities],
        "cited": result.cited,
        "facts": [
            {
                **fact_view(h.fact, lk),
                "score": round(h.score, 4),
                "similarity": round(h.similarity, 4),
                "hop": h.hop,
                "cited": h.fact.short_id in result.cited,
            }
            for h in result.hits
        ],
        "warnings": [w.__dict__ for w in result.warnings],
    }


@router.post("/query")
def query(req: QueryRequest, mesh: MeshDep, embedder: EmbedderDep) -> dict[str, Any]:
    started = perf_counter()
    context = normalize_context(req.context) if req.context else None
    result = Retriever(mesh, embedder, mesh.llm).query(req.question, req.as_of, context)
    body = query_view(result, Lookup(mesh.store))
    body["seconds"] = round(perf_counter() - started, 3)

    if req.compare:
        started = perf_counter()
        base = NaiveRAG(mesh.store, embedder, mesh.llm).query(req.question, mesh._clock())
        body["baseline"] = {
            "answer": base.answer,
            "answered_by": base.answered_by,
            "llm_error": base.llm_error or None,
            "cited": base.cited,
            "chunks": [
                {"id": c.id, "source_id": c.source_id, "text": c.text, "score": round(c.score, 4)}
                for c in base.chunks
            ],
            "seconds": round(perf_counter() - started, 3),
        }
    return body
