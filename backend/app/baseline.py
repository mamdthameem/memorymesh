"""Naive append-only RAG: the baseline MemoryMesh is compared against (CLAUDE.md 5.5 and 6).

What most agent memories do today: every raw input becomes a text chunk, a question retrieves
the top-k most similar chunks, and the same LLM answers from them. No graph, no validity
windows, no conflict detection, no trust. To keep the comparison fair, each chunk still shows
its date and source name, so the LLM could in principle work out which note is newer.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime

from app.config import THRESHOLDS, Thresholds
from app.embeddings import Embedder, cosine
from app.llm import LLMClient, LLMError
from app.retrieval import split_citation_groups
from app.store.base import MemoryStore

BASELINE_SYSTEM_PROMPT = """\
You answer questions for an AI agent using ONLY the notes provided. Each note has an id like N3.
Cite the notes you use in square brackets, like [N3]. If the notes do not answer the question,
say you do not know. Be brief: one to three sentences.

Return JSON only: {"answer": "<text with [N..] citations>", "cited": ["N3", ...]}"""


@dataclass
class Chunk:
    id: str  # "N3" in the prompt
    source_id: str
    text: str
    score: float = 0.0


@dataclass
class BaselineResult:
    answer: str
    answered_by: str  # "llm" | "template" | "none"
    chunks: list[Chunk] = field(default_factory=list)
    cited: list[str] = field(default_factory=list)
    llm_error: str = ""


class NaiveRAG:
    def __init__(
        self,
        store: MemoryStore,
        embedder: Embedder,
        llm: LLMClient | None = None,
        th: Thresholds = THRESHOLDS,
    ) -> None:
        self.store = store
        self.embedder = embedder
        self.llm = llm
        self.th = th

    def chunks(self) -> list[Chunk]:
        """Every input we ever received, exactly as received (append-only)."""
        out = []
        for source in self.store.list_sources():
            if not source.raw_snippet.strip():
                continue
            when = (source.observed_at or source.created_at).date().isoformat()
            text = f"({when}, {source.name}) {source.raw_snippet.strip()}"
            out.append(Chunk(id=f"N{len(out) + 1}", source_id=source.id, text=text))
        return out

    def query(self, question: str, today: datetime | None = None) -> BaselineResult:
        """`today` tells the LLM the current date, as MemoryMesh's answer prompt does."""
        chunks = self.chunks()
        if not chunks:
            return BaselineResult("I have no notes that answer this.", "none")
        vectors = self.embedder.embed([question, *(c.text for c in chunks)])
        for chunk, vec in zip(chunks, vectors[1:], strict=True):
            chunk.score = max(cosine(vectors[0], vec), 0.0)
        top = sorted(chunks, key=lambda c: c.score, reverse=True)[: self.th.baseline_top_k]

        result = BaselineResult("", "none", chunks=top)
        if self.llm is not None:
            try:
                notes = "\n".join(f"[{c.id}] {c.text}" for c in top)
                date = f"Today: {today.date().isoformat()}\n" if today else ""
                data = self.llm.complete_json(
                    BASELINE_SYSTEM_PROMPT, f"{date}Question: {question}\n\nNotes:\n{notes}", 600
                )
                if not isinstance(data, dict) or not isinstance(data.get("answer"), str):
                    raise LLMError("answer JSON is missing the 'answer' text")
                known = {c.id for c in top}
                result.answer = split_citation_groups(data["answer"], "N").strip()
                result.cited = [c for c in re.findall(r"\[(N\d+)\]", result.answer) if c in known]
                result.answered_by = "llm"
            except LLMError as exc:
                result.llm_error = str(exc)
        if result.answered_by != "llm":
            result.answer = f"Most similar note: {top[0].text} [{top[0].id}]"
            result.cited = [top[0].id]
            result.answered_by = "template"
        return result
