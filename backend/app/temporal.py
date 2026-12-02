"""Temporal reasoning: which facts were true at a given moment ("as of" queries).

A fact is valid at time t when valid_from <= t < valid_to (world time). A missing valid_from
means "start unknown", so the fact is treated as already valid; a missing valid_to means
"still valid". Rejected facts are never valid. Superseded facts ARE valid inside their window:
that is what lets us answer "what did prod-server-01 run in March?".
"""

from __future__ import annotations

from datetime import datetime

from app.models import Fact, FactStatus, utcnow
from app.normalize import contexts_overlap
from app.store.base import MemoryStore


def is_valid_at(fact: Fact, at: datetime) -> bool:
    if fact.status == FactStatus.REJECTED:
        return False
    started = fact.valid_from is None or fact.valid_from <= at
    not_ended = fact.valid_to is None or at < fact.valid_to
    return started and not_ended


def facts_as_of(
    store: MemoryStore,
    at: datetime | None = None,
    subject_id: str | None = None,
    predicate: str | None = None,
    context: dict[str, str] | None = None,
) -> list[Fact]:
    """Facts valid at `at` (default: now), optionally filtered by subject, predicate, context."""
    at = at or utcnow()
    return [
        fact
        for fact in store.find_facts(subject_id=subject_id, predicate=predicate)
        if is_valid_at(fact, at) and (context is None or contexts_overlap(fact.context, context))
    ]
