"""Data model for MemoryMesh (also described in docs/architecture.md).

Two kinds of models live here:
- Stored records: Entity, Source, Fact, Edge, Conflict, ResolutionLog.
- Inputs: SourceInput, FactDraft, FactRef (what extraction or an API caller hands us).

Every datetime is stored timezone-aware in UTC so comparisons never mix naive and aware values.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AfterValidator, BaseModel, Field, model_validator


def utcnow() -> datetime:
    return datetime.now(UTC)


def new_id() -> str:
    return uuid4().hex


def as_utc(value: datetime) -> datetime:
    """Treat naive datetimes as UTC; convert aware ones to UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


UTCDateTime = Annotated[datetime, AfterValidator(as_utc)]
Probability = Annotated[float, Field(ge=0.0, le=1.0)]


# --------------------------------------------------------------------------- enums


class SourceType(StrEnum):
    CHAT = "chat"
    DOCUMENT = "document"
    SYSTEM_LOG = "system_log"
    API = "api"
    USER = "user"


class FactStatus(StrEnum):
    ACTIVE = "active"  # currently believed
    SUPERSEDED = "superseded"  # was true, replaced by a newer or more specific fact
    CONFLICTED = "conflicted"  # contradicts another credible fact; waiting in the Conflict Inbox
    REJECTED = "rejected"  # judged wrong; kept for the record, never deleted
    NEEDS_REVIEW = "needs_review"  # something it depends on changed


# Statuses that still describe the present (possibly with a warning attached).
LIVE_STATUSES = frozenset({FactStatus.ACTIVE, FactStatus.CONFLICTED, FactStatus.NEEDS_REVIEW})


class Action(StrEnum):
    """What the contradiction engine decided for a new fact against an existing one."""

    NEW = "NEW"  # nothing to compare against: stored as a new memory
    DUPLICATE = "DUPLICATE"
    SUPERSEDE = "SUPERSEDE"
    REFINE = "REFINE"
    COEXIST = "COEXIST"
    CONFLICT = "CONFLICT"
    REJECT = "REJECT"
    HISTORICAL = "HISTORICAL"


class DecidedBy(StrEnum):
    RULE = "rule"
    LLM = "llm"
    USER = "user"


class Cardinality(StrEnum):
    SINGLE = "single"  # one value at a time (e.g. Python version)
    MULTI = "multi"  # many values allowed (e.g. installed packages)


class EdgeType(StrEnum):
    """Fact-to-fact relationships. Entity->Fact and Fact->Source links come from
    `Fact.subject_id` and `Fact.source_ids`."""

    SUPERSEDES = "SUPERSEDES"
    REFINES = "REFINES"
    CONFLICTS_WITH = "CONFLICTS_WITH"
    DEPENDS_ON = "DEPENDS_ON"


# --------------------------------------------------------------------------- stored records


class Entity(BaseModel):
    id: str = Field(default_factory=new_id)
    name: str  # canonical name, e.g. "prod-server-01"
    type: str = "thing"
    aliases: list[str] = Field(default_factory=list)


class Source(BaseModel):
    id: str = Field(default_factory=new_id)
    short_id: str = ""  # "S3", assigned by the store
    type: SourceType
    name: str
    trust: Probability
    created_at: UTCDateTime = Field(default_factory=utcnow)  # when we received it
    observed_at: UTCDateTime | None = None  # when the source says it observed this
    raw_snippet: str = ""


class Fact(BaseModel):
    id: str = Field(default_factory=new_id)
    short_id: str = ""  # "F12", assigned by the store; used in citations
    subject_id: str
    predicate: str  # canonical snake_case, e.g. "runs_python_version"
    object: str
    object_type: Literal["value", "entity"] = "value"
    object_entity_id: str | None = None
    # e.g. {"env": "prod"}. Facts whose contexts disagree on a shared key can coexist.
    context: dict[str, str] = Field(default_factory=dict)

    # World time: when the fact is true. None = unknown start / still valid.
    valid_from: UTCDateTime | None = None
    valid_to: UTCDateTime | None = None
    # System time: when we learned it / stopped believing it (bi-temporal).
    recorded_at: UTCDateTime = Field(default_factory=utcnow)
    retracted_at: UTCDateTime | None = None

    status: FactStatus = FactStatus.ACTIVE
    status_reason: str = ""  # human-readable "why is it in this status"
    confidence: Probability
    source_ids: list[str] = Field(default_factory=list)
    embedding: list[float] | None = None


class Edge(BaseModel):
    type: EdgeType
    from_id: str
    to_id: str
    created_at: UTCDateTime = Field(default_factory=utcnow)


class Conflict(BaseModel):
    """An entry in the Conflict Inbox: two facts that cannot both be true."""

    id: str = Field(default_factory=new_id)
    short_id: str = ""  # "C2", assigned by the store
    fact_ids: list[str]  # [existing fact, new fact]
    reason: str
    created_at: UTCDateTime = Field(default_factory=utcnow)
    resolved_at: UTCDateTime | None = None
    resolution: str = ""  # e.g. "winner F3" / "coexist"


class ResolutionLog(BaseModel):
    """One machine-readable decision. The UI shows these as the decision trace."""

    id: str = Field(default_factory=new_id)
    timestamp: UTCDateTime = Field(default_factory=utcnow)
    action: Action
    reason: str
    decided_by: DecidedBy
    confidence: Probability = 1.0  # how sure the decider was (rules are deterministic: 1.0)
    new_fact_id: str | None = None  # None when the new information was merged as a duplicate
    new_fact_summary: str = ""
    candidate_fact_id: str | None = None
    source_id: str | None = None


# --------------------------------------------------------------------------- inputs


class SourceInput(BaseModel):
    type: SourceType
    name: str
    trust: Probability
    raw_snippet: str = ""


class FactRef(BaseModel):
    """Points at an existing fact, either by id or by what it says.

    Extraction can only describe a dependency in words ("depends on prod-server-01 running
    Python 3.10"), so subject + predicate (+ optional object) is resolved against the store.
    """

    fact_id: str | None = None
    subject: str | None = None
    predicate: str | None = None
    object: str | None = None

    @model_validator(mode="after")
    def _needs_id_or_description(self) -> FactRef:
        if not self.fact_id and not (self.subject and self.predicate):
            raise ValueError("FactRef needs either fact_id or subject + predicate")
        return self


class FactDraft(BaseModel):
    """A fact before normalization and resolution (output of extraction, or direct input)."""

    subject: str
    subject_type: str = "thing"
    predicate: str
    object: str
    object_type: Literal["value", "entity"] = "value"
    context: dict[str, str] = Field(default_factory=dict)
    valid_from: UTCDateTime | None = None
    depends_on: list[FactRef] = Field(default_factory=list)
