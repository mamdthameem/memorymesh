"""The ingest pipeline: steps 2-6 of CLAUDE.md Section 5.1, plus Conflict Inbox resolution.

    FactDraft --normalize--> Fact --match candidates--> resolution.resolve() --> decisions
              --apply: write facts, edges, conflicts, log--> dependency propagation

Step 1 (LLM extraction from raw text, extraction.py) produces the FactDrafts: see ingest_text().
Callers that already have structured facts (demo loader, eval) call ingest() directly, so the
demo keeps working even when the LLM is slow or down.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from app.config import THRESHOLDS, Thresholds
from app.dependencies import propagate_change
from app.extraction import ExtractionError, extract_facts
from app.llm import LLMClient
from app.models import (
    LIVE_STATUSES,
    Action,
    Conflict,
    DecidedBy,
    Edge,
    EdgeType,
    Entity,
    Fact,
    FactDraft,
    FactRef,
    FactStatus,
    ResolutionLog,
    Source,
    SourceInput,
    as_utc,
    utcnow,
)
from app.normalize import (
    PredicateRegistry,
    contexts_overlap,
    normalize_context,
    normalize_entity_name,
    values_equal,
)
from app.provenance import corroborate, decay, penalize
from app.resolution import Decision, Judge, resolve
from app.store.base import MemoryStore


@dataclass
class IngestOutcome:
    fact: Fact  # where this information now lives: a new fact, a merged one, or a rejected one
    actions: list[Action]
    log: list[ResolutionLog]


@dataclass
class IngestResult:
    source: Source
    outcomes: list[IngestOutcome] = field(default_factory=list)
    flagged: list[Fact] = field(default_factory=list)  # dependents now marked needs_review


@dataclass
class ConflictResolution:
    conflict: Conflict
    facts: list[Fact]
    flagged: list[Fact]


def _day(moment: datetime | None) -> str:
    return moment.date().isoformat() if moment else "unknown date"


class MemoryMesh:
    """The memory engine. Storage, predicate registry, LLM, judge and clock are all injectable."""

    def __init__(
        self,
        store: MemoryStore,
        registry: PredicateRegistry | None = None,
        judge: Judge | None = None,
        thresholds: Thresholds = THRESHOLDS,
        clock=utcnow,
        llm: LLMClient | None = None,  # only needed for ingest_text()
    ) -> None:
        self.store = store
        self.registry = registry or PredicateRegistry()
        self.judge = judge
        self.th = thresholds
        self._clock = clock
        self.llm = llm

    # ================================================================== ingest

    def ingest_text(
        self, text: str, source: SourceInput, observed_at: datetime | None = None
    ) -> IngestResult:
        """Raw text -> LLM extraction (step 1) -> ingest(). Raises ExtractionError on failure."""
        if self.llm is None:
            raise ExtractionError("no LLM configured; send structured facts instead")
        drafts = extract_facts(
            self.llm,
            text,
            as_utc(observed_at) if observed_at else None,
            self.registry,
            known_entities=[e.name for e in self.store.list_entities()],
        )
        if not source.raw_snippet:  # keep the original words as provenance
            source = source.model_copy(update={"raw_snippet": text.strip()[:1000]})
        return self.ingest(drafts, source, observed_at)

    def ingest(
        self,
        drafts: Iterable[FactDraft],
        source: SourceInput,
        observed_at: datetime | None = None,
    ) -> IngestResult:
        """Store facts from one source. `observed_at` dates every fact that has no own date."""
        now = self._clock()
        observed_at = as_utc(observed_at) if observed_at else None
        stored_source = self.store.add_source(
            Source(
                type=source.type,
                name=source.name,
                trust=source.trust,
                raw_snippet=source.raw_snippet,
                created_at=now,
                observed_at=observed_at,
            )
        )
        drafts = list(drafts)
        result = IngestResult(source=stored_source)

        # Pass 1: steps 2-5 for every fact of this message
        ended: list[Fact] = []
        for draft in drafts:
            outcome, ended_here = self._ingest_one(draft, stored_source, observed_at, now)
            result.outcomes.append(outcome)
            ended.extend(ended_here)

        # Pass 2: dependencies. Done after the whole batch, so a fact may depend on another
        # fact from the same message ("lib X works because the server runs Python 3.10").
        for draft, outcome in zip(drafts, result.outcomes, strict=True):
            outcome.fact = self._link_dependencies(outcome.fact, draft.depends_on, now)

        # Step 6: whatever depended on facts that stopped being current may now be wrong
        for fact in ended:
            result.flagged.extend(propagate_change(self.store, fact, self.th))
        return result

    def _ingest_one(
        self, draft: FactDraft, source: Source, observed_at: datetime | None, now: datetime
    ) -> tuple[IngestOutcome, list[Fact]]:
        # Step 2: normalize
        subject = self._get_or_create_entity(draft.subject, draft.subject_type)
        spec = self.registry.spec(draft.predicate)
        obj, obj_entity_id = draft.object.strip(), None
        if draft.object_type == "entity":
            obj_entity = self._get_or_create_entity(draft.object)
            obj, obj_entity_id = obj_entity.name, obj_entity.id

        new = Fact(
            subject_id=subject.id,
            predicate=spec.name,
            object=obj,
            object_type=draft.object_type,
            object_entity_id=obj_entity_id,
            context=normalize_context(draft.context),
            valid_from=draft.valid_from or observed_at,
            recorded_at=now,
            confidence=source.trust,  # we believe a fact as much as we trust its source
            source_ids=[source.id],
        )
        summary = self._describe(subject.name, new)

        # Step 3: candidates = everything already known about this subject + predicate
        candidates = self.store.find_facts(subject_id=subject.id, predicate=spec.name)
        # Step 4: decide
        decisions = resolve(new, source.trust, candidates, spec, self.judge, self.th)
        # Step 5: write
        fact, ended, log = self._apply(new, decisions, source, summary, now)
        return IngestOutcome(fact=fact, actions=[e.action for e in log], log=log), ended

    # ------------------------------------------------------------------ step 5: apply

    def _apply(
        self, new: Fact, decisions: list[Decision], source: Source, summary: str, now: datetime
    ) -> tuple[Fact, list[Fact], list[ResolutionLog]]:
        """Write the decisions. Returns (resulting fact, facts that stopped being current, log)."""
        log: list[ResolutionLog] = []

        def record(decision: Decision, new_fact_id: str | None) -> None:
            entry = ResolutionLog(
                timestamp=now,
                action=decision.action,
                reason=decision.reason,
                decided_by=decision.decided_by,
                confidence=decision.confidence,
                new_fact_id=new_fact_id,
                new_fact_summary=summary,
                candidate_fact_id=decision.candidate.id if decision.candidate else None,
                source_id=source.id,
            )
            log.append(self.store.add_log(entry))

        # Nothing known yet -> brand-new memory
        if not decisions:
            stored = self.store.add_fact(new)
            record(
                Decision(Action.NEW, "Nothing known yet about this subject and property.", None),
                stored.id,
            )
            return stored, [], log

        # REJECT wins over everything: a rejected claim must not change any other fact
        rejects = [d for d in decisions if d.action == Action.REJECT]
        if rejects:
            new.status = FactStatus.REJECTED
            new.retracted_at = now
            new.status_reason = rejects[0].reason
            stored = self.store.add_fact(new)  # kept for the record, never deleted
            for decision in rejects:
                record(decision, stored.id)
            return stored, [], log

        # DUPLICATE: no new fact; the existing one gains a source and confidence
        duplicates = [d for d in decisions if d.action == Action.DUPLICATE]
        if duplicates:
            best = max(
                duplicates,
                key=lambda d: (d.candidate.status in LIVE_STATUSES, d.candidate.confidence),
            )
            target = best.candidate
            before = target.confidence
            if source.id not in target.source_ids:
                target.source_ids.append(source.id)
                target.confidence = corroborate(before, source.trust)
            target = self.store.update_fact(target)
            best.reason += f" Confidence {before:.2f} → {target.confidence:.2f}."
            record(best, None)
            return target, [], log

        # Everything else stores the new fact and may change the candidates
        stored = self.store.add_fact(new)
        ended: list[Fact] = []
        conflicts_with: list[str] = []
        for decision in decisions:
            cand = self.store.get_fact(decision.candidate.id)  # fresh copy
            if decision.action == Action.SUPERSEDE:
                cand.valid_to = new.valid_from or now
                cand.status = FactStatus.SUPERSEDED
                cand.status_reason = (
                    f"Superseded by {stored.short_id} ('{stored.object}') "
                    f"from {_day(cand.valid_to)}."
                )
                ended.append(self.store.update_fact(cand))
                self._edge(EdgeType.SUPERSEDES, stored, cand, now)
            elif decision.action == Action.REFINE:
                if new.valid_from:
                    cand.valid_to = new.valid_from
                cand.status = FactStatus.SUPERSEDED
                cand.status_reason = (
                    f"Refined by {stored.short_id}: '{stored.object}' is more specific."
                )
                self.store.update_fact(cand)  # still true, just less precise: no propagation
                self._edge(EdgeType.REFINES, stored, cand, now)
            elif decision.action == Action.CONFLICT:
                cand.status = FactStatus.CONFLICTED
                cand.confidence = penalize(cand.confidence, self.th)
                cand.status_reason = (
                    f"Conflicts with {stored.short_id} ('{stored.object}'); in the Conflict Inbox."
                )
                self.store.update_fact(cand)
                self._edge(EdgeType.CONFLICTS_WITH, stored, cand, now)
                self.store.add_conflict(
                    Conflict(fact_ids=[cand.id, stored.id], reason=decision.reason, created_at=now)
                )
                conflicts_with.append(cand.short_id)
            # COEXIST changes nothing; HISTORICAL is placed on the timeline below
            record(decision, stored.id)

        if any(d.action == Action.HISTORICAL for d in decisions):
            stored = self._place_in_history(stored, now)
        if conflicts_with:
            stored.status = FactStatus.CONFLICTED
            stored.confidence = penalize(stored.confidence, self.th)
            stored.status_reason = (
                f"Conflicts with {', '.join(conflicts_with)}; in the Conflict Inbox."
            )
        stored = self.store.update_fact(stored)
        return stored, ended, log

    def _place_in_history(self, fact: Fact, now: datetime) -> Fact:
        """Insert a late-arriving fact into the timeline of its subject + predicate.

        Example: we know 3.10 (Jan) and 3.12 (Jun). Now "3.11 in March" arrives.
        Result: 3.10 Jan-Mar, 3.11 Mar-Jun, 3.12 Jun-now.
        """
        versions = [
            f
            for f in self.store.find_facts(subject_id=fact.subject_id, predicate=fact.predicate)
            if f.id != fact.id
            and f.status != FactStatus.REJECTED
            and f.valid_from is not None
            and contexts_overlap(f.context, fact.context)
        ]
        later = [f for f in versions if f.valid_from > fact.valid_from]
        earlier = [f for f in versions if f.valid_from < fact.valid_from]
        if not later:
            return fact

        successor = min(later, key=lambda f: f.valid_from)
        fact.valid_to = successor.valid_from
        fact.status = FactStatus.SUPERSEDED
        fact.status_reason = (
            f"Historical (arrived late): valid until {successor.short_id} "
            f"('{successor.object}') took over on {_day(successor.valid_from)}."
        )
        self._edge(EdgeType.SUPERSEDES, successor, fact, now)

        if earlier:
            predecessor = max(earlier, key=lambda f: f.valid_from)
            if predecessor.valid_to is None or predecessor.valid_to > fact.valid_from:
                predecessor.valid_to = fact.valid_from
                predecessor.status = FactStatus.SUPERSEDED
                predecessor.status_reason = (
                    f"Superseded by {fact.short_id} ('{fact.object}') from "
                    f"{_day(fact.valid_from)} (late-arriving history)."
                )
                self.store.update_fact(predecessor)
                self._edge(EdgeType.SUPERSEDES, fact, predecessor, now)
        return fact

    # ------------------------------------------------------------------ dependencies

    def _link_dependencies(self, fact: Fact, refs: list[FactRef], now: datetime) -> Fact:
        for ref in refs:
            target = self._resolve_ref(ref)
            if target is None or target.id == fact.id:
                continue
            if self.store.get_edges(EdgeType.DEPENDS_ON, from_id=fact.id, to_id=target.id):
                continue
            self._edge(EdgeType.DEPENDS_ON, fact, target, now)
            # Depending on something that is already outdated -> needs review right away
            if target.status in (FactStatus.SUPERSEDED, FactStatus.REJECTED) and (
                fact.status == FactStatus.ACTIVE
            ):
                fact.status = FactStatus.NEEDS_REVIEW
                fact.confidence = decay(fact.confidence, 1, self.th)
                fact.status_reason = (
                    f"Depends on {target.short_id}, which is already {target.status.value}. "
                    f"{target.short_id}: {target.status_reason}"
                )
                fact = self.store.update_fact(fact)
        return fact

    def _resolve_ref(self, ref: FactRef) -> Fact | None:
        """Find the fact a FactRef points to; prefer current facts, then the most recent."""
        if ref.fact_id:
            return self.store.get_fact(ref.fact_id)
        entity = self.store.find_entity(normalize_entity_name(ref.subject))
        if entity is None:
            return None
        facts = [
            f
            for f in self.store.find_facts(entity.id, self.registry.canonical(ref.predicate))
            if f.status != FactStatus.REJECTED
        ]
        if ref.object is not None:
            facts = [
                f
                for f in facts
                if values_equal(f.object, ref.object)
                or f.object == normalize_entity_name(ref.object)
            ]
        live = [f for f in facts if f.status in LIVE_STATUSES]
        return (live or facts or [None])[-1]

    # ================================================================== conflict inbox

    def resolve_conflict(
        self, conflict_id: str, winner_fact_id: str | None = None
    ) -> ConflictResolution:
        """A human settles a conflict: pick a winner, or `None` to say both are true."""
        conflict = self.store.get_conflict(conflict_id)
        if conflict is None:
            raise KeyError(f"unknown conflict {conflict_id}")
        if conflict.resolved_at is not None:
            raise ValueError(f"{conflict.short_id} is already resolved")
        now = self._clock()
        a, b = (self.store.get_fact(fid) for fid in conflict.fact_ids)
        flagged: list[Fact] = []

        if winner_fact_id is None:
            self._close(conflict, now, "coexist")
            for fact in (a, b):
                fact.confidence = max(fact.confidence, self.th.user_resolution_confidence)
                self._release(fact, f"User confirmed in {conflict.short_id} that both can be true.")
            action = Action.COEXIST
            reason = f"User decided {a.short_id} and {b.short_id} can both be true."
            winner, loser = b, a
        else:
            if winner_fact_id in (a.id, a.short_id):
                winner, loser = a, b
            elif winner_fact_id in (b.id, b.short_id):
                winner, loser = b, a
            else:
                raise ValueError(f"{winner_fact_id} is not part of {conflict.short_id}")
            self._close(conflict, now, f"winner {winner.short_id}")

            loser.status = FactStatus.REJECTED
            loser.retracted_at = now
            loser.status_reason = (
                f"Rejected by user in {conflict.short_id}; {winner.short_id} was kept instead."
            )
            loser = self.store.update_fact(loser)
            # The loser's other open conflicts are moot now
            for other in self._open_conflicts_of(loser.id):
                self._close(other, now, f"auto: {loser.short_id} was rejected")
                partner_id = next(fid for fid in other.fact_ids if fid != loser.id)
                self._release(
                    self.store.get_fact(partner_id),
                    f"Its conflict partner {loser.short_id} was rejected by the user.",
                )
            flagged = propagate_change(self.store, loser, self.th)

            winner = self.store.get_fact(winner.id)
            winner.confidence = self.th.user_resolution_confidence
            self._release(winner, f"Chosen by user in {conflict.short_id}.")
            action = Action.REJECT
            reason = (
                f"User kept {winner.short_id} ('{winner.object}') and rejected "
                f"{loser.short_id} ('{loser.object}')."
            )

        self.store.add_log(
            ResolutionLog(
                timestamp=now,
                action=action,
                reason=reason,
                decided_by=DecidedBy.USER,
                new_fact_id=winner.id,
                candidate_fact_id=loser.id,
                new_fact_summary=f"Conflict {conflict.short_id}",
            )
        )
        return ConflictResolution(
            conflict=self.store.get_conflict(conflict.id),
            facts=[self.store.get_fact(a.id), self.store.get_fact(b.id)],
            flagged=flagged,
        )

    def _open_conflicts_of(self, fact_id: str) -> list[Conflict]:
        return [c for c in self.store.list_conflicts(open_only=True) if fact_id in c.fact_ids]

    def _close(self, conflict: Conflict, now: datetime, resolution: str) -> None:
        conflict.resolved_at = now
        conflict.resolution = resolution
        self.store.update_conflict(conflict)

    def _release(self, fact: Fact, reason: str) -> None:
        """Make a fact active again, unless it is still part of another open conflict."""
        if fact.status == FactStatus.CONFLICTED and not self._open_conflicts_of(fact.id):
            fact.status = FactStatus.ACTIVE
        fact.status_reason = reason
        self.store.update_fact(fact)

    # ================================================================== helpers

    def _get_or_create_entity(self, raw_name: str, entity_type: str = "thing") -> Entity:
        name = normalize_entity_name(raw_name)
        if not name:
            raise ValueError("entity name is empty")
        entity = self.store.find_entity(name)
        if entity is None:
            return self.store.add_entity(Entity(name=name, type=entity_type))
        if entity.type == "thing" and entity_type != "thing":  # learn a better type
            entity.type = entity_type
            entity = self.store.update_entity(entity)
        return entity

    def _edge(self, edge_type: EdgeType, src: Fact, dst: Fact, now: datetime) -> None:
        self.store.add_edge(Edge(type=edge_type, from_id=src.id, to_id=dst.id, created_at=now))

    @staticmethod
    def _describe(subject_name: str, fact: Fact) -> str:
        context = f" {fact.context}" if fact.context else ""
        return f"{subject_name} {fact.predicate} = {fact.object}{context} ({_day(fact.valid_from)})"


def create_mesh(settings=None) -> MemoryMesh:
    """The production wiring: Neo4j store (if configured) + Groq LLM for extraction and judge.

    Without a GROQ_API_KEY the engine still runs: rules only, ambiguous cases become CONFLICT,
    and only structured facts can be ingested.
    """
    from app.config import get_settings
    from app.judge import LLMJudge
    from app.llm import GroqClient
    from app.store import create_store

    s = settings or get_settings()
    llm = GroqClient.from_settings(s) if s.groq_api_key else None
    return MemoryMesh(create_store(s), judge=LLMJudge(llm) if llm else None, llm=llm)
