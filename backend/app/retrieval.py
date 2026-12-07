"""Context-aware retrieval and cited answers (read path in docs/architecture.md).

    question --parse--> (moment, entities, context)          rules only, no LLM
             --filter-> facts valid at that moment, in that context
             --rank---> similarity x confidence x recency (+1 graph hop)
             --answer-> LLM answers ONLY from those facts and cites [F12]
                        (template answer if the LLM is missing, slow or invalid)
             --warn---> conflicted / needs_review / low-confidence / no-longer-current facts

The time filter is what a plain vector store cannot do: "in March" returns the fact that was
valid in March, not the one that is most similar or most recent.
"""

from __future__ import annotations

import calendar
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from app.config import THRESHOLDS, Thresholds
from app.embeddings import Embedder, cosine
from app.llm import LLMClient, LLMError
from app.models import LIVE_STATUSES, EdgeType, Entity, Fact, FactStatus, as_utc
from app.normalize import contexts_overlap
from app.pipeline import MemoryMesh
from app.temporal import is_valid_at

# ============================================================================ question parsing

_MONTHS = {
    name: number
    for number, names in enumerate(
        [
            ("january", "jan"),
            ("february", "feb"),
            ("march", "mar"),
            ("april", "apr"),
            ("may",),
            ("june", "jun"),
            ("july", "jul"),
            ("august", "aug"),
            ("september", "sep", "sept"),
            ("october", "oct"),
            ("november", "nov"),
            ("december", "dec"),
        ],
        start=1,
    )
    for name in names
}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "six": 6}

# A month is only read as a date after a cue word, so "what may change" is not May.
_MONTH_DATE = re.compile(
    rf"\b(?P<cue>in|as of|during|on|by|around|at|before)\s+(?:the\s+)?"
    rf"(?:(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?)?"
    rf"(?P<month>{_MONTH_RE})\b\.?"
    rf"(?:\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b)?"
    rf"(?:,?\s+(?P<year>\d{{4}})\b)?"
)
_ISO_DATE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_YEAR_ONLY = re.compile(r"\b(?:in|during|as of)\s+(\d{4})\b")
_AGO = re.compile(r"\b(\d+|a|an|one|two|three|four|six)\s+(day|week|month|year)s?\s+ago\b")
_LAST = re.compile(r"\blast\s+(week|month|year)\b")

# Context words people use for the values stored in fact contexts
_CONTEXT_SYNONYMS = {
    "production": "prod",
    "prd": "prod",
    "stage": "staging",
    "stg": "staging",
    "development": "dev",
    "testing": "test",
}

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)*")


def tokens(text: str) -> list[str]:
    """'Does billing-lib v2 run on Prod_Server_01?' -> [does, billing, lib, v2, ..., 01]"""
    return _TOKEN.findall(text.lower().replace("_", " "))


def _end_of_day(year: int, month: int, day: int) -> datetime:
    return datetime(year, month, day, 23, 59, 59, tzinfo=UTC)


def _months_back(moment: datetime, months: int) -> datetime:
    month_index = moment.year * 12 + moment.month - 1 - months
    year, month = divmod(month_index, 12)
    day = min(moment.day, calendar.monthrange(year, month + 1)[1])
    return moment.replace(year=year, month=month + 1, day=day)


def parse_time(question: str, now: datetime) -> tuple[datetime | None, str]:
    """Find the moment a question asks about. Returns (moment or None for "now", matched text).

    - "2026-03-15"                      -> that day (end of day)
    - "in March", "as of March 2026"    -> the 15th of that month (a month means "during it");
                                           without a year, the most recent March up to now
    - "on 3 March" / "on March 3, 2026" -> that day
    - "before June"                     -> the last moment of May
    - "in 2025"                         -> July 1st of that year
    - "3 months ago", "last month"      -> relative to now
    """
    q = question.lower()
    if m := _ISO_DATE.search(q):
        year, month, day = (int(g) for g in m.groups())
        try:
            return _end_of_day(year, month, day), m.group(0)
        except ValueError:
            pass  # not a real date, keep looking

    if m := _MONTH_DATE.search(q):
        month = _MONTHS[m["month"]]
        day = m["d1"] or m["d2"]
        if m["year"]:
            year = int(m["year"])
        else:  # most recent such month that has started by now
            year = now.year if month <= now.month else now.year - 1
        try:
            if m["cue"] == "before":
                moment = datetime(year, month, 1, tzinfo=UTC) - timedelta(seconds=1)
            elif day:
                moment = _end_of_day(year, month, int(day))
            else:
                moment = datetime(year, month, 15, 12, tzinfo=UTC)
        except ValueError:
            return None, ""
        return min(moment, now), m.group(0).strip()

    if m := _YEAR_ONLY.search(q):
        return min(datetime(int(m[1]), 7, 1, tzinfo=UTC), now), m.group(0)

    if m := _AGO.search(q):
        count = int(m[1]) if m[1].isdigit() else _NUMBER_WORDS[m[1]]
        unit = m[2]
        if unit == "day":
            return now - timedelta(days=count), m.group(0)
        if unit == "week":
            return now - timedelta(weeks=count), m.group(0)
        return _months_back(now, count * (12 if unit == "year" else 1)), m.group(0)

    if m := _LAST.search(q):
        unit = m[1]
        if unit == "week":
            return now - timedelta(weeks=1), m.group(0)
        return _months_back(now, 12 if unit == "year" else 1), m.group(0)

    return None, ""


def split_citation_groups(text: str, prefix: str) -> str:
    """'[F2, F3]' -> '[F2][F3]', so every cited id is checked (and clickable) on its own."""
    group = rf"\[\s*({prefix}\d+(?:\s*[,;]\s*{prefix}\d+)+)\s*\]"
    return re.sub(
        group, lambda m: "".join(f"[{c}]" for c in re.split(r"\s*[,;]\s*", m.group(1))), text
    )


@dataclass
class ParsedQuestion:
    question: str
    as_of: datetime | None  # None = now
    time_phrase: str  # the words the moment came from ("in March"), or "" / "as_of parameter"
    entities: list[Entity]
    context: dict[str, str] | None


def find_entities(question: str, entities: list[Entity]) -> tuple[list[Entity], set[int]]:
    """Entities named in the question, matched on whole tokens ("prod server 01" works too).

    Returns the entities and the token positions they used, so those tokens are not read again
    as context words ("prod" inside "prod-server-01" is not the prod environment).
    """
    q_tokens = tokens(question)
    forms = sorted(
        ((tokens(name), e) for e in entities for name in (e.name, *e.aliases) if tokens(name)),
        key=lambda pair: len(pair[0]),
        reverse=True,  # longest names first: "payments-team" before "payments"
    )
    used: set[int] = set()
    found: dict[str, Entity] = {}
    for form, entity in forms:
        n = len(form)
        for start in range(len(q_tokens) - n + 1):
            span = set(range(start, start + n))
            if q_tokens[start : start + n] == form and not span & used:
                used |= span
                found.setdefault(entity.id, entity)
    return list(found.values()), used


def find_context(
    question: str, known: dict[str, set[str]], skip: set[int]
) -> dict[str, str] | None:
    """{"env": {"prod", "staging"}} + "... in staging?" -> {"env": "staging"}"""
    context: dict[str, str] = {}
    for i, token in enumerate(tokens(question)):
        if i in skip:
            continue
        for word in {token, _CONTEXT_SYNONYMS.get(token, token)}:
            for key, values in known.items():
                if word in values:
                    context.setdefault(key, word)
    return context or None


# ============================================================================ results


@dataclass
class Hit:
    fact: Fact
    score: float
    similarity: float
    hop: int  # 0 = about an entity in the question (or semantic match), 1 = one graph hop away


@dataclass
class AnswerWarning:
    fact_id: str
    short_id: str
    kind: str  # conflicted | needs_review | low_confidence | no_longer_current
    message: str


@dataclass
class QueryResult:
    parsed: ParsedQuestion
    at: datetime
    hits: list[Hit]
    answer: str
    answered_by: str  # "llm" | "template" | "none"
    cited: list[str]  # short ids, e.g. ["F2"]
    warnings: list[AnswerWarning] = field(default_factory=list)
    llm_error: str = ""
    entity_names: dict[str, str] = field(default_factory=dict)


# ============================================================================ the retriever

ANSWER_SYSTEM_PROMPT = """\
You answer questions for an AI agent using ONLY the memory facts provided. Each fact has an id
like F12, a validity window, a status, a confidence and its sources.

Rules:
- Use only the listed facts. If they do not answer the question, say you do not know.
- Every factual statement must cite the fact ids it uses, in square brackets: [F12].
- The facts are already filtered to the moment asked about ("as of"); answer for that moment.
- Status CONFLICTED: credible sources disagree. Present both values; do not pick a winner.
- Status NEEDS_REVIEW: something this fact depends on has changed, so it may be outdated.
  Say so.
- Be brief: one to three sentences.

Return JSON only: {"answer": "<text with [F..] citations>", "cited": ["F12", ...]}"""


def _day(moment: datetime | None) -> str:
    return moment.date().isoformat() if moment else "?"


class Retriever:
    def __init__(
        self,
        mesh: MemoryMesh,
        embedder: Embedder,
        llm: LLMClient | None = None,
        th: Thresholds = THRESHOLDS,
    ) -> None:
        self.mesh = mesh
        self.store = mesh.store
        self.embedder = embedder
        self.llm = llm
        self.th = th

    # ------------------------------------------------------------------ parse

    def parse(
        self,
        question: str,
        as_of: datetime | None = None,
        context: dict[str, str] | None = None,
        *,
        facts: list[Fact] | None = None,
    ) -> ParsedQuestion:
        now = self.mesh._clock()
        if as_of is not None:  # an explicit parameter beats words in the question
            moment, phrase = min(as_utc(as_of), now), "as_of parameter"
        else:
            moment, phrase = parse_time(question, now)
        entities, used = find_entities(question, self.store.list_entities())
        if context is None:
            known: dict[str, set[str]] = {}
            for f in facts if facts is not None else self.store.find_facts():
                for key, value in f.context.items():
                    known.setdefault(key, set()).add(value)
            context = find_context(question, known, used)
        return ParsedQuestion(question, moment, phrase, entities, context)

    # ------------------------------------------------------------------ retrieve

    def retrieve(self, parsed: ParsedQuestion, facts: list[Fact] | None = None) -> list[Hit]:
        now = self.mesh._clock()
        at = parsed.as_of or now
        asking_now = parsed.as_of is None
        all_facts = facts if facts is not None else self.store.find_facts()

        def usable(f: Fact) -> bool:
            if not is_valid_at(f, at):  # outside its validity window, or rejected
                return False
            if asking_now and f.status not in LIVE_STATUSES:
                return False  # e.g. refined by a more specific fact
            return parsed.context is None or contexts_overlap(f.context, parsed.context)

        pool = [f for f in all_facts if usable(f)]
        if not pool:
            return []

        hops: dict[str, int] = {}
        if parsed.entities:
            ids = {e.id for e in parsed.entities}
            for f in pool:
                if f.subject_id in ids or f.object_entity_id in ids:
                    hops[f.id] = 0
            # One graph hop: facts about the entities those facts point to, and facts linked to
            # them by a dependency ("billing-lib works on X" <-> "X runs Python 3.10").
            near = {f.object_entity_id for f in pool if hops.get(f.id) == 0 and f.object_entity_id}
            linked: set[str] = set()
            for edge in self.store.get_edges(EdgeType.DEPENDS_ON):
                if hops.get(edge.from_id) == 0:
                    linked.add(edge.to_id)
                if hops.get(edge.to_id) == 0:
                    linked.add(edge.from_id)
            for f in pool:
                if f.id not in hops and (f.subject_id in near or f.id in linked):
                    hops[f.id] = 1
            pool = [f for f in pool if f.id in hops]

        names = {e.id: e.name for e in self.store.list_entities()}
        texts = [self.fact_text(f, names) for f in pool]
        vectors = self.embedder.embed([parsed.question, *texts])
        q_vec, f_vecs = vectors[0], vectors[1:]

        hits = []
        for f, vec in zip(pool, f_vecs, strict=True):
            similarity = max(cosine(q_vec, vec), 0.0)
            hop = hops.get(f.id, 0)
            score = similarity * f.confidence * self._recency(f, at)
            if hop:
                score *= self.th.retrieval_hop_weight
            hits.append(Hit(f, score, similarity, hop))
        hits.sort(key=lambda h: h.score, reverse=True)
        return hits[: self.th.retrieval_top_k]

    def _recency(self, fact: Fact, at: datetime) -> float:
        start = fact.valid_from or fact.recorded_at
        age_days = max((at - start).total_seconds() / 86400, 0.0)
        decay = 0.5 ** (age_days / self.th.recency_half_life_days)
        return self.th.recency_floor + (1 - self.th.recency_floor) * decay

    @staticmethod
    def fact_text(fact: Fact, names: dict[str, str]) -> str:
        context = " ".join(f"{k} {v}" for k, v in sorted(fact.context.items()))
        subject = names.get(fact.subject_id, "")
        return f"{subject} {fact.predicate.replace('_', ' ')} {fact.object} {context}".strip()

    # ------------------------------------------------------------------ answer

    def query(
        self,
        question: str,
        as_of: datetime | None = None,
        context: dict[str, str] | None = None,
    ) -> QueryResult:
        facts = self.store.find_facts()  # one read, shared by parse and retrieve
        parsed = self.parse(question, as_of, context, facts=facts)
        at = parsed.as_of or self.mesh._clock()
        hits = self.retrieve(parsed, facts)
        names = {e.id: e.name for e in self.store.list_entities()}
        result = QueryResult(parsed, at, hits, "", "none", [], entity_names=names)

        if not hits:
            result.answer = "I have no memory that answers this" + (
                f" for {_day(parsed.as_of)}." if parsed.as_of else "."
            )
            return result

        if self.llm is not None:
            try:
                result.answer, result.cited = self._llm_answer(parsed, at, hits, names)
                result.answered_by = "llm"
            except LLMError as exc:
                result.llm_error = str(exc)
        if result.answered_by != "llm":
            result.answer, result.cited = self._template_answer(hits, names)
            result.answered_by = "template"

        used = [h.fact for h in hits if h.fact.short_id in result.cited] or [hits[0].fact]
        result.warnings = self._warnings(used, parsed, self.mesh._clock())
        return result

    def _fact_line(self, fact: Fact, names: dict[str, str]) -> str:
        window = f"{_day(fact.valid_from) if fact.valid_from else 'unknown'} → " + (
            _day(fact.valid_to) if fact.valid_to else "still valid"
        )
        sources = ", ".join(
            f"{s.name} ({s.type}, trust {s.trust:.2f})"
            for s in (self.store.get_source(sid) for sid in fact.source_ids)
            if s is not None
        )
        status = fact.status.value.upper()
        if fact.status_reason and fact.status != FactStatus.ACTIVE:
            status += f" ({fact.status_reason})"
        return (
            f"[{fact.short_id}] {self.fact_text(fact, names)} | valid {window} | "
            f"status {status} | confidence {fact.confidence:.2f} | sources: {sources or 'none'}"
        )

    def _llm_answer(
        self, parsed: ParsedQuestion, at: datetime, hits: list[Hit], names: dict[str, str]
    ) -> tuple[str, list[str]]:
        moment = f"{_day(at)} ({parsed.time_phrase})" if parsed.as_of else f"now ({_day(at)})"
        lines = "\n".join(self._fact_line(h.fact, names) for h in hits)
        context = f"\nContext: {parsed.context}" if parsed.context else ""
        user = f"Question: {parsed.question}\nAs of: {moment}{context}\n\nFacts:\n{lines}"
        data = self.llm.complete_json(ANSWER_SYSTEM_PROMPT, user, max_tokens=700)
        return self._validate(data, hits)

    @staticmethod
    def _validate(data: Any, hits: list[Hit]) -> tuple[str, list[str]]:
        """Keep only citations of facts we actually retrieved: no invented provenance."""
        if not isinstance(data, dict) or not isinstance(data.get("answer"), str):
            raise LLMError("answer JSON is missing the 'answer' text")
        known = {h.fact.short_id for h in hits}
        answer = split_citation_groups(data["answer"], "F")
        answer = re.sub(r"\[(F\d+)\]", lambda m: m.group(0) if m.group(1) in known else "", answer)
        answer = re.sub(r"\s{2,}", " ", answer).strip()
        if not answer:
            raise LLMError("empty answer")
        listed = data.get("cited") if isinstance(data.get("cited"), list) else []
        in_text = re.findall(r"\[(F\d+)\]", answer)
        cited = [c for c in dict.fromkeys([*in_text, *map(str, listed)]) if c in known]
        return answer, cited

    def _template_answer(self, hits: list[Hit], names: dict[str, str]) -> tuple[str, list[str]]:
        """No LLM: state the best-ranked facts plainly, grouped by subject + property."""
        groups: dict[tuple[str, str], list[Fact]] = {}
        for h in hits:
            if h.hop == 0 or not groups:
                groups.setdefault((h.fact.subject_id, h.fact.predicate), []).append(h.fact)
        parts, cited = [], []
        for (subject_id, predicate), facts in list(groups.items())[:3]:
            values = []
            for f in facts:
                context = "".join(f" ({k}={v})" for k, v in sorted(f.context.items()))
                values.append(f"{f.object}{context} [{f.short_id}]")
                cited.append(f.short_id)
            joiner = " vs " if any(f.status == FactStatus.CONFLICTED for f in facts) else ", "
            parts.append(
                f"{names.get(subject_id, '?')} {predicate.replace('_', ' ')}: {joiner.join(values)}"
            )
        return "From memory: " + "; ".join(parts) + ".", cited

    def _warnings(
        self, used: list[Fact], parsed: ParsedQuestion, now: datetime
    ) -> list[AnswerWarning]:
        out: list[AnswerWarning] = []
        for f in used:
            if f.status == FactStatus.CONFLICTED:
                out.append(AnswerWarning(f.id, f.short_id, "conflicted", f.status_reason))
            elif f.status == FactStatus.NEEDS_REVIEW:
                out.append(AnswerWarning(f.id, f.short_id, "needs_review", f.status_reason))
            if f.confidence < self.th.low_confidence_warning:
                out.append(
                    AnswerWarning(
                        f.id,
                        f.short_id,
                        "low_confidence",
                        f"{f.short_id} has low confidence ({f.confidence:.2f}).",
                    )
                )
            if parsed.as_of is not None and f.valid_to is not None and f.valid_to <= now:
                out.append(
                    AnswerWarning(
                        f.id,
                        f.short_id,
                        "no_longer_current",
                        f"{f.short_id} was true on {_day(parsed.as_of)} but ended on "
                        f"{_day(f.valid_to)}. {f.status_reason}".strip(),
                    )
                )
        return out
