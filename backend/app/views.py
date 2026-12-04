"""Turn stored records into API-friendly dicts: entity names and short ids (F4, S2) resolved.

The UI should never need a second request just to show "prod-server-01" instead of a UUID.
A Lookup caches entities/sources/facts for one request, because every Neo4j round trip costs
~100+ ms from a laptop.
"""

from __future__ import annotations

from typing import Any

from app.models import Conflict, Fact, ResolutionLog, Source
from app.store.base import MemoryStore


class Lookup:
    def __init__(self, store: MemoryStore) -> None:
        self.store = store
        self._entity_names: dict[str, str] | None = None
        self._facts: dict[str, Fact] | None = None
        self._sources: dict[str, Source] = {}

    def entity_name(self, entity_id: str | None) -> str:
        if entity_id is None:
            return ""
        if self._entity_names is None:
            self._entity_names = {e.id: e.name for e in self.store.list_entities()}
        if entity_id not in self._entity_names:  # created after the cache was filled
            entity = self.store.get_entity(entity_id)
            self._entity_names[entity_id] = entity.name if entity else "?"
        return self._entity_names[entity_id]

    def fact(self, fact_id: str | None) -> Fact | None:
        if fact_id is None:
            return None
        if self._facts is None:
            self._facts = {f.id: f for f in self.store.find_facts()}
        if fact_id not in self._facts:
            found = self.store.get_fact(fact_id)
            if found is None:
                return None
            self._facts[fact_id] = found
        return self._facts[fact_id]

    def short(self, fact_id: str | None) -> str | None:
        fact = self.fact(fact_id)
        return fact.short_id if fact else None

    def source(self, source_id: str) -> Source | None:
        if source_id not in self._sources:
            found = self.store.get_source(source_id)
            if found is None:
                return None
            self._sources[source_id] = found
        return self._sources[source_id]


def fact_label(fact: Fact, lk: Lookup) -> str:
    context = "".join(f" [{k}={v}]" for k, v in sorted(fact.context.items()))
    return f"{lk.entity_name(fact.subject_id)} {fact.predicate} = {fact.object}{context}"


def source_view(source: Source) -> dict[str, Any]:
    return source.model_dump(mode="json")


def fact_view(fact: Fact, lk: Lookup) -> dict[str, Any]:
    sources = [s for s in (lk.source(sid) for sid in fact.source_ids) if s is not None]
    return {
        **fact.model_dump(mode="json", exclude={"embedding"}),
        "subject": lk.entity_name(fact.subject_id),
        "label": fact_label(fact, lk),
        "sources": [
            {"id": s.id, "short_id": s.short_id, "name": s.name, "type": s.type, "trust": s.trust}
            for s in sources
        ],
    }


def log_view(entry: ResolutionLog, lk: Lookup) -> dict[str, Any]:
    source = lk.source(entry.source_id) if entry.source_id else None
    return {
        **entry.model_dump(mode="json"),
        "new_fact_short_id": lk.short(entry.new_fact_id),
        "candidate_fact_short_id": lk.short(entry.candidate_fact_id),
        "source_name": source.name if source else None,
    }


def conflict_view(conflict: Conflict, lk: Lookup) -> dict[str, Any]:
    facts = [lk.fact(fid) for fid in conflict.fact_ids]
    return {
        **conflict.model_dump(mode="json"),
        "facts": [fact_view(f, lk) for f in facts if f is not None],
    }
