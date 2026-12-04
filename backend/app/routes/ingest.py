"""POST /ingest: raw text (LLM extraction) and/or structured facts -> resolution decisions."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, model_validator

from app.extraction import ExtractionError
from app.models import FactDraft, SourceInput
from app.pipeline import IngestResult
from app.routes.deps import LockDep, MeshDep
from app.views import Lookup, fact_view, log_view, source_view

router = APIRouter(tags=["memory"])


class IngestRequest(BaseModel):
    text: str | None = None
    # Optional pre-extracted facts. When given, the LLM is not called at all (used by the demo
    # loader and eval, so they work even if the LLM is slow or down).
    facts: list[FactDraft] | None = None
    source: SourceInput
    observed_at: datetime | None = None

    @model_validator(mode="after")
    def _needs_input(self) -> IngestRequest:
        if not (self.text and self.text.strip()) and not self.facts:
            raise ValueError("send 'text', 'facts', or both")
        return self


def ingest_view(result: IngestResult, lk: Lookup) -> dict[str, Any]:
    return {
        "source": source_view(result.source),
        "results": [
            {
                "fact": fact_view(lk.store.get_fact(o.fact.id) or o.fact, lk),
                "actions": o.actions,
                "log": [log_view(e, lk) for e in o.log],
            }
            for o in result.outcomes
        ],
        "flagged": [fact_view(f, lk) for f in result.flagged],
    }


@router.post("/ingest")
def ingest(req: IngestRequest, mesh: MeshDep, lock: LockDep) -> dict[str, Any]:
    with lock:
        try:
            if req.facts:
                source = req.source
                if req.text and not source.raw_snippet:  # keep the original words as provenance
                    source = source.model_copy(update={"raw_snippet": req.text.strip()[:1000]})
                result = mesh.ingest(req.facts, source, req.observed_at)
            else:
                result = mesh.ingest_text(req.text or "", req.source, req.observed_at)
        except ExtractionError as exc:
            raise HTTPException(502, f"{exc}. You can send structured 'facts' instead.") from exc
        return ingest_view(result, Lookup(mesh.store))
