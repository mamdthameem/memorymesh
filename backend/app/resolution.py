"""Contradiction engine (pipeline step 4; rule order in docs/architecture.md).

For a new fact N and every existing fact C with the same subject + predicate, decide ONE action:

    DUPLICATE  same information again            -> merge sources, raise confidence
    COEXIST    both can be true                  -> keep both
    REFINE     N is a more specific version of C -> N takes over, C kept as less precise
    REJECT     low-trust N contradicts a well-established C -> store N as rejected
    SUPERSEDE  N is newer than C                 -> C ends where N begins
    HISTORICAL N is older than C (arrived late)  -> N is placed into the past
    CONFLICT   both credible, no way to order    -> keep both, send to the Conflict Inbox

Deterministic rules run first. Only when no rule applies is the (optional) LLM judge asked; if
the judge is missing, times out or answers nonsense, the safe default is CONFLICT, so a human
decides instead of the system guessing.

This module only *decides*. Writing the outcome to the store happens in pipeline.py.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel, Field

from app.config import THRESHOLDS, Thresholds
from app.models import Action, Cardinality, DecidedBy, Fact, FactStatus
from app.normalize import PredicateSpec, contexts_overlap, is_more_specific, values_equal


@dataclass
class Decision:
    action: Action
    reason: str
    candidate: Fact | None
    decided_by: DecidedBy = DecidedBy.RULE
    confidence: float = 1.0  # how sure the decider is; rules are deterministic


class JudgeVerdict(BaseModel):
    """The structured answer the LLM judge must return."""

    action: Action
    reason: str
    confidence: float = Field(ge=0.0, le=1.0)


class Judge(Protocol):
    """Anything callable that rules on a pair the rules could not settle (an LLM, a fake)."""

    def __call__(
        self, new: Fact, new_trust: float, candidate: Fact, spec: PredicateSpec
    ) -> JudgeVerdict | dict: ...


def _when(fact: Fact) -> str:
    return fact.valid_from.date().isoformat() if fact.valid_from else "unknown date"


# --------------------------------------------------------------------------- rules


def decide_by_rules(
    new: Fact,
    new_trust: float,
    cand: Fact,
    spec: PredicateSpec,
    th: Thresholds = THRESHOLDS,
) -> Decision | None:
    """Apply the deterministic rules to a *live* candidate. None means "no rule applies".

    The order matters and is deliberate:
    - Agreement checks (duplicate / coexist / refine) come first: they are not contradictions.
    - REJECT comes before the time rules, so a newer but untrustworthy claim cannot overwrite
      an established fact just by being newer.
    """
    same_value = values_equal(new.object, cand.object)
    overlap = contexts_overlap(new.context, cand.context)

    # Rule 1: same value in an overlapping context
    if same_value and overlap:
        return Decision(Action.DUPLICATE, f"Same value as {cand.short_id}; adds a source.", cand)

    # Rule 2: different contexts are different worlds (prod vs staging)
    if not overlap:
        return Decision(
            Action.COEXIST,
            f"Different context ({cand.context} vs {new.context}); both can be true.",
            cand,
        )

    # Rule 3: the predicate allows many values at once
    if spec.cardinality == Cardinality.MULTI:
        return Decision(
            Action.COEXIST, f"'{spec.name}' allows several values at the same time.", cand
        )

    # From here on: single-valued predicate, same context, different values.

    # Rule 6 (checked early): a more precise value is not a contradiction
    if is_more_specific(new.object, cand.object):
        return Decision(
            Action.REFINE,
            f"'{new.object}' is a more specific form of '{cand.object}' ({cand.short_id}).",
            cand,
        )
    if is_more_specific(cand.object, new.object):
        return Decision(
            Action.DUPLICATE,
            f"'{new.object}' is a less specific form of '{cand.object}' ({cand.short_id}); "
            "counted as agreement.",
            cand,
        )

    # Rule 7: a low-trust source contradicting a well-established fact
    if (
        new_trust < th.credible_threshold
        and cand.confidence >= th.reject_min_existing_confidence
        and cand.confidence - new_trust >= th.reject_trust_gap
    ):
        return Decision(
            Action.REJECT,
            f"Source trust {new_trust:.2f} is too low to overturn {cand.short_id} "
            f"('{cand.object}', confidence {cand.confidence:.2f}).",
            cand,
        )

    # Rules 4 + 5: both facts are dated, so time decides
    if new.valid_from and cand.valid_from:
        if new.valid_from > cand.valid_from:
            return Decision(
                Action.SUPERSEDE,
                f"Newer value: '{new.object}' from {_when(new)} replaces '{cand.object}' "
                f"({cand.short_id}, from {_when(cand)}).",
                cand,
            )
        if new.valid_from < cand.valid_from:
            return Decision(
                Action.HISTORICAL,
                f"Older information arrived late: '{new.object}' ({_when(new)}) predates "
                f"'{cand.object}' ({cand.short_id}, from {_when(cand)}).",
                cand,
            )

    # Rule 8: no usable time information and both sides credible
    if (new.valid_from is None or cand.valid_from is None) and (
        new_trust >= th.credible_threshold and cand.confidence >= th.credible_threshold
    ):
        return Decision(
            Action.CONFLICT,
            f"'{new.object}' contradicts '{cand.object}' ({cand.short_id}); both sources are "
            "credible and there is no date to order them.",
            cand,
        )

    return None  # ambiguous: e.g. same date with different values, or two weak sources


def match_history(new: Fact, past: Fact) -> Decision | None:
    """A superseded fact is history: it is not a contradiction that it differs from the present.

    The only thing a new fact can do to it is corroborate it: same value, same context, and a
    date that falls inside the old fact's validity window.
    """
    if new.valid_from is None or past.valid_from is None:
        return None
    if not values_equal(new.object, past.object) or not contexts_overlap(new.context, past.context):
        return None
    if past.valid_from <= new.valid_from and (
        past.valid_to is None or new.valid_from < past.valid_to
    ):
        return Decision(
            Action.DUPLICATE,
            f"Confirms the past value '{past.object}' ({past.short_id}) for {_when(new)}.",
            past,
        )
    return None


# --------------------------------------------------------------------------- LLM fallback


def ask_judge(
    judge: Judge | None, new: Fact, new_trust: float, cand: Fact, spec: PredicateSpec
) -> Decision:
    """Ask the LLM judge about a case the rules could not settle. Never raises."""

    def safe_default(why: str) -> Decision:
        return Decision(
            Action.CONFLICT,
            f"No rule could decide between '{new.object}' and '{cand.object}' ({cand.short_id}) "
            f"and {why}; kept both as a conflict for a human to resolve.",
            cand,
        )

    if judge is None:
        return safe_default("no LLM judge is configured")
    try:
        verdict = JudgeVerdict.model_validate(judge(new, new_trust, cand, spec))
    except Exception as exc:  # timeouts, network errors, invalid JSON: ingest must not break
        return safe_default(f"the LLM judge failed ({type(exc).__name__})")

    if verdict.action == Action.NEW:
        return safe_default("the LLM judge returned an invalid action")
    if verdict.action == Action.HISTORICAL and not (new.valid_from and cand.valid_from):
        return safe_default("the LLM judge chose HISTORICAL without dates to place it")
    return Decision(
        verdict.action,
        f"LLM judge: {verdict.reason}",
        cand,
        decided_by=DecidedBy.LLM,
        confidence=verdict.confidence,
    )


# --------------------------------------------------------------------------- entry point


def resolve(
    new: Fact,
    new_trust: float,
    candidates: Iterable[Fact],
    spec: PredicateSpec,
    judge: Judge | None = None,
    th: Thresholds = THRESHOLDS,
) -> list[Decision]:
    """One decision per relevant candidate. An empty list means "nothing to compare: NEW"."""
    decisions: list[Decision] = []
    for cand in candidates:
        if cand.status == FactStatus.REJECTED:
            continue  # rejected facts never block or support anything
        if cand.status == FactStatus.SUPERSEDED:
            decision = match_history(new, cand)
        else:
            decision = decide_by_rules(new, new_trust, cand, spec, th) or ask_judge(
                judge, new, new_trust, cand, spec
            )
        if decision is not None:
            decisions.append(decision)
    return decisions
