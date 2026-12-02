"""Fact extraction (pipeline step 1): raw text -> FactDrafts, using the LLM in JSON mode.

The LLM only *reads*; it never decides what memory should do with a fact (that is the rules'
job in resolution.py). Its output is validated fact by fact: one malformed fact is dropped
instead of failing the whole message.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError, field_validator

from app.llm import LLMClient, LLMError
from app.models import FactDraft, FactRef, as_utc
from app.normalize import PredicateRegistry

log = logging.getLogger(__name__)

MAX_KNOWN_ENTITIES = 100  # keeps the prompt small

SYSTEM_PROMPT = """\
You extract atomic facts from text for a long-term memory system.
Return ONLY a JSON object: {"facts": [ ... ]}. Each fact has these keys:
- "subject": the thing the fact is about, named as in the text (e.g. "prod-server-01")
- "subject_type": one word: server, service, library, database, team, person, project or thing
- "predicate": the property, in snake_case. Use a known predicate below whenever one fits.
- "object": the value, ALWAYS a string. Versions stay strings: "3.10", never 3.1.
  For version predicates give only the number: "3.12", not "Python 3.12".
- "object_type": "entity" if the object is a system component (server, service, library,
  database) that can have facts of its own; otherwise "value" (people's names are values).
- "context": qualifiers that limit where the fact holds, e.g. {"env": "staging"}; {} if none.
- "valid_from": "YYYY-MM-DD" if the text says WHEN this became true (resolve relative dates
  like "last week" or "since June" against the observation date); null if it does not.
- "depends_on": facts this fact explicitly relies on, as
  [{"subject": ..., "predicate": ..., "object": ...}]; [] if none. Example: "billing-lib v2
  works on prod-server-01 because the server runs Python 3.10" -> the works_on fact depends
  on {"subject": "prod-server-01", "predicate": "runs_python_version", "object": "3.10"}.
Rules:
- Extract only what the text states. Never add outside knowledge or guesses.
- One fact per (subject, predicate, object); split lists into separate facts.
- If something changed, extract the new state (and the old one only if its time is given).
- Reuse a known entity's exact name when the text refers to it.
- No facts in the text -> {"facts": []}."""


class ExtractionError(Exception):
    """Extraction failed as a whole (LLM unavailable or answer unusable)."""


# --------------------------------------------------------------------------- LLM output schema


class _Ref(BaseModel):
    subject: str
    predicate: str
    object: str | None = None

    @field_validator("object", mode="before")
    @classmethod
    def _to_str(cls, v: Any) -> Any:
        return None if v is None else str(v)


class _ExtractedFact(BaseModel):
    subject: str = Field(min_length=1)
    subject_type: str = "thing"
    predicate: str = Field(min_length=1)
    object: str = Field(min_length=1)
    object_type: Literal["value", "entity"] = "value"
    context: dict[str, str] = Field(default_factory=dict)
    valid_from: datetime | None = None
    depends_on: list[_Ref] = Field(default_factory=list)

    @field_validator("object", mode="before")
    @classmethod
    def _object_to_str(cls, v: Any) -> Any:
        # Defensive: if the model still sends a number, keep what we can as text
        return str(v).strip() if isinstance(v, int | float) else v

    @field_validator("object_type", mode="before")
    @classmethod
    def _object_type(cls, v: Any) -> str:
        return "entity" if str(v).strip().lower() == "entity" else "value"

    @field_validator("context", mode="before")
    @classmethod
    def _context(cls, v: Any) -> dict[str, str]:
        if not isinstance(v, dict):
            return {}
        return {str(k): str(val) for k, val in v.items() if val not in (None, "")}

    @field_validator("valid_from", mode="before")
    @classmethod
    def _date(cls, v: Any) -> datetime | None:
        if not v:
            return None
        try:
            return as_utc(datetime.fromisoformat(str(v).replace("Z", "+00:00")))
        except ValueError:
            return None  # an unreadable date is dropped, not the whole fact

    @field_validator("depends_on", mode="before")
    @classmethod
    def _deps(cls, v: Any) -> list:
        return v if isinstance(v, list) else []


# --------------------------------------------------------------------------- prompt + parsing


def build_user_prompt(
    text: str,
    observed_at: datetime | None,
    registry: PredicateRegistry,
    known_entities: Iterable[str] = (),
) -> str:
    def how_many(spec) -> str:
        return "one value at a time" if spec.cardinality == "single" else "many values"

    predicates = "\n".join(
        f"- {spec.name} ({how_many(spec)}): {spec.description}" for spec in registry.all()
    )
    entities = ", ".join(list(known_entities)[:MAX_KNOWN_ENTITIES]) or "(none yet)"
    when = observed_at.date().isoformat() if observed_at else "unknown"
    return (
        f"Known predicates:\n{predicates}\n\n"
        f"Known entities: {entities}\n\n"
        f"Observation date: {when}\n\n"
        f'Text:\n"""\n{text.strip()}\n"""'
    )


def parse_facts(data: dict[str, Any]) -> tuple[list[FactDraft], int]:
    """LLM JSON -> FactDrafts. Returns (drafts, number of malformed facts dropped)."""
    raw_facts = data.get("facts")
    if not isinstance(raw_facts, list):
        raise ExtractionError("the LLM answer has no 'facts' list")
    drafts: list[FactDraft] = []
    dropped = 0
    for raw in raw_facts:
        try:
            fact = _ExtractedFact.model_validate(raw)
        except ValidationError:
            dropped += 1
            continue
        drafts.append(
            FactDraft(
                subject=fact.subject,
                subject_type=fact.subject_type,
                predicate=fact.predicate,
                object=fact.object,
                object_type=fact.object_type,
                context=fact.context,
                valid_from=fact.valid_from,
                depends_on=[
                    FactRef(subject=r.subject, predicate=r.predicate, object=r.object)
                    for r in fact.depends_on
                ],
            )
        )
    if dropped:
        log.warning("extraction dropped %d malformed fact(s)", dropped)
    return drafts, dropped


def extract_facts(
    llm: LLMClient,
    text: str,
    observed_at: datetime | None = None,
    registry: PredicateRegistry | None = None,
    known_entities: Iterable[str] = (),
) -> list[FactDraft]:
    if not text.strip():
        return []
    prompt = build_user_prompt(text, observed_at, registry or PredicateRegistry(), known_entities)
    try:
        data = llm.complete_json(SYSTEM_PROMPT, prompt, max_tokens=2048)
    except LLMError as exc:
        raise ExtractionError(f"LLM extraction failed: {exc}") from exc
    drafts, _ = parse_facts(data)
    return drafts
