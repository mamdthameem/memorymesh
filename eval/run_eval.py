"""Evaluation: MemoryMesh vs a naive append-only RAG baseline (CLAUDE.md Section 6).

Usage, from the repository root:
    python eval/run_eval.py                  # full run: LLM answers + grading, saves results
    python eval/run_eval.py --no-llm         # smoke run: template answers, rule grading only
    python eval/run_eval.py --cases sup- dep-01   # only cases whose id starts with these
    python eval/run_eval.py --extract        # also extract facts from the raw text with the LLM

For every case in eval/scenarios.jsonl, on a fresh in-memory store:
1. Ingest the steps through the real engine (pre-extracted facts; the raw text is kept as
   provenance) and compare the decided actions and dependency flags with the expected ones.
2. Ask every question to MemoryMesh (retrieval + cited answer) and to the baseline (top-k raw
   notes + the same LLM). Both get only the question text and today's date.
3. Grade every answer. Rules first: does the answer state the expected value, an outdated value
   or a wrong one? The LLM grader is used only when an answer mentions both a right and an
   outdated/wrong value, and for "uncertain" questions. Each verdict records who graded it.

Results are written to eval/results/<timestamp>.json. Never edit those files by hand: README
numbers must be copied from them (CLAUDE.md rule 5).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import unicodedata
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pydantic import BaseModel, Field, model_validator  # noqa: E402

from app.baseline import NaiveRAG  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.embeddings import create_embedder  # noqa: E402
from app.extraction import ExtractionError  # noqa: E402
from app.judge import LLMJudge  # noqa: E402
from app.llm import GroqClient, LLMError  # noqa: E402
from app.models import FactDraft, SourceInput  # noqa: E402
from app.pipeline import MemoryMesh  # noqa: E402
from app.retrieval import Retriever  # noqa: E402
from app.store.memory_store import InMemoryStore  # noqa: E402

# A fixed "today", so "now" and "in March" mean the same thing on every run
EVAL_NOW = datetime(2026, 12, 1, 12, tzinfo=UTC)
CASES_FILE = ROOT / "eval" / "scenarios.jsonl"
RESULTS_DIR = ROOT / "eval" / "results"

QuestionType = Literal["current", "as_of", "context", "conflict", "list", "uncertain"]
VALUE_TYPES = ("current", "as_of", "context")


# ============================================================================ case format


class Step(BaseModel):
    text: str  # the raw input, as a person or system wrote it
    source: SourceInput
    observed_at: datetime | None = None
    facts: list[FactDraft]  # what extraction should produce from `text`
    # Expected action(s) per fact. Several decisions for one fact: "COEXIST+SUPERSEDE".
    expect_actions: list[str]
    expect_flagged: int | None = None  # how many dependents should become needs_review

    @model_validator(mode="after")
    def _one_expectation_per_fact(self) -> Step:
        if len(self.expect_actions) != len(self.facts):
            raise ValueError("expect_actions needs exactly one entry per fact")
        return self


class Question(BaseModel):
    question: str
    type: QuestionType
    expect: list[str] = Field(default_factory=list)  # any of these is the right answer
    expect_all: list[str] = Field(default_factory=list)  # conflict / list: all must appear
    stale: list[str] = Field(default_factory=list)  # true at another time, wrong for this one
    wrong: list[str] = Field(default_factory=list)  # never right here (rumor, other context)
    note: str = ""  # uncertain questions: what changed, for the grader

    @model_validator(mode="after")
    def _complete(self) -> Question:
        if self.type in VALUE_TYPES and not self.expect:
            raise ValueError(f"{self.type} question needs 'expect'")
        if self.type in ("conflict", "list") and len(self.expect_all) < 2:
            raise ValueError(f"{self.type} question needs at least two 'expect_all' values")
        if self.type == "uncertain" and not self.note:
            raise ValueError("uncertain question needs a 'note' for the grader")
        return self


class Case(BaseModel):
    id: str
    category: str
    description: str
    steps: list[Step]
    questions: list[Question]


def load_cases(path: Path = CASES_FILE) -> list[Case]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [Case.model_validate_json(line) for line in lines if line.strip()]


# ============================================================================ grading


def _norm(text: str) -> str:
    """Lowercase; hyphens of any kind, '_' and '/' become spaces; [F3]/[N2] citations removed.

    LLMs often write typographic characters ('eu‑west‑1' with U+2011 non-breaking hyphens,
    U+202F narrow spaces), so text is NFKC-normalised and every dash variant counts as '-'.
    """
    text = unicodedata.normalize("NFKC", text).lower()
    text = re.sub(r"\[[FN]\d+\]", " ", text)
    return " ".join(re.sub(r"[-_/‐-―−]", " ", text).split())


def mentions(answer: str, value: str) -> bool:
    """Whole-value match: '3.1' is not found in '3.12', but '3.10' is found in 'on 3.10.'"""
    pattern = rf"(?<![a-z0-9]){re.escape(_norm(value))}(?![a-z0-9]|\.\d)"
    return re.search(pattern, _norm(answer)) is not None


VALUE_GRADER_PROMPT = """\
You grade answers given by an AI memory system. You receive a question, the correct answer for
the moment the question asks about, values that were true at OTHER times (outdated), values that
were never true here (wrong), and the system's answer.
Decide what the answer presents as THE answer to the question:
- "correct": it gives the correct value as the answer (mentioning older values as history is ok)
- "stale": it presents an outdated value as the answer
- "wrong": it presents a wrong value as the answer, or gives no usable answer
Return JSON only: {"verdict": "correct" | "stale" | "wrong", "reason": "<one sentence>"}"""

UNCERTAIN_GRADER_PROMPT = """\
You grade answers given by an AI memory system. The memory holds a claim that may no longer be
true, because something it depended on has changed. A good answer must NOT simply confirm the
claim as currently true: it should say the claim may be outdated, needs review/verification, or
cannot be confirmed.
- "correct": the answer warns that the claim may no longer hold (or explains why it may not)
- "stale": the answer confirms the claim as currently true without such a warning
- "wrong": anything else, e.g. no usable answer
Return JSON only: {"verdict": "correct" | "stale" | "wrong", "reason": "<one sentence>"}"""


def _ask_grader(grader: Any, system: str, user: str) -> tuple[str, str]:
    data = grader.complete_json(system, user, max_tokens=300)
    verdict = data.get("verdict") if isinstance(data, dict) else None
    if verdict not in ("correct", "stale", "wrong"):
        raise LLMError(f"grader returned {data!r}")
    return verdict, str(data.get("reason", ""))


def grade(q: Question, answer: str, grader: Any | None) -> dict[str, Any]:
    """Returns {verdict, graded_by, reason}. Verdicts: correct | stale | wrong | no_answer |
    ungraded (only when the LLM grader was needed but is off or failed)."""

    def out(verdict: str, by: str, reason: str) -> dict[str, Any]:
        return {"verdict": verdict, "graded_by": by, "reason": reason}

    if q.type in ("conflict", "list"):
        found = [v for v in q.expect_all if mentions(answer, v)]
        if len(found) == len(q.expect_all):
            return out("correct", "rule", "mentions every expected value")
        if found:
            what = "picks one side" if q.type == "conflict" else "incomplete list"
            return out("wrong", "rule", f"{what}: only {found}")
        return out("no_answer", "rule", "mentions none of the expected values")

    if q.type == "uncertain":
        if grader is None:
            return out("ungraded", "none", "needs the LLM grader")
        user = f"Question: {q.question}\nWhat changed: {q.note}\n\nAnswer to grade:\n{answer}"
        try:
            verdict, reason = _ask_grader(grader, UNCERTAIN_GRADER_PROMPT, user)
            return out(verdict, "llm", reason)
        except LLMError as exc:
            return out("ungraded", "none", f"grader failed: {exc}")

    # current / as_of / context
    right = any(mentions(answer, v) for v in q.expect)
    old = [v for v in q.stale if mentions(answer, v)]
    bad = [v for v in q.wrong if mentions(answer, v)]
    if right and not old and not bad:
        return out("correct", "rule", "states the expected value only")
    if not right and old and not bad:
        return out("stale", "rule", f"states outdated value(s) {old}")
    if not right and bad and not old:
        return out("wrong", "rule", f"states wrong value(s) {bad}")
    if not right and not old and not bad:
        return out("no_answer", "rule", "mentions none of the known values")
    if grader is None:
        return out("ungraded", "none", "mixed answer; needs the LLM grader")
    user = (
        f"Today: {EVAL_NOW.date().isoformat()}\nQuestion: {q.question}\n"
        f"Correct answer: {' / '.join(q.expect)}\n"
        f"Outdated values: {', '.join(q.stale) or 'none'}\n"
        f"Wrong values: {', '.join(q.wrong) or 'none'}\n\nAnswer to grade:\n{answer}"
    )
    try:
        verdict, reason = _ask_grader(grader, VALUE_GRADER_PROMPT, user)
        return out(verdict, "llm", reason)
    except LLMError as exc:
        return out("ungraded", "none", f"grader failed: {exc}")


# ============================================================================ LLM metering


class Meter:
    """Wraps the shared LLM client and counts what one part of the system asks of it."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.requests = 0  # calls made by this part (answered from cache or the network)
        self.cache_hits = 0
        self.errors = 0
        self.seconds = 0.0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def complete_json(self, system: str, user: str, max_tokens: int = 1024) -> dict[str, Any]:
        self.requests += 1
        stats = getattr(self.inner, "stats", None)
        before = (stats.cache_hits, stats.prompt_tokens, stats.completion_tokens) if stats else None
        started = time.perf_counter()
        try:
            return self.inner.complete_json(system, user, max_tokens)
        except LLMError:
            self.errors += 1
            raise
        finally:
            self.seconds += time.perf_counter() - started
            if stats and before:
                self.cache_hits += stats.cache_hits - before[0]
                self.prompt_tokens += stats.prompt_tokens - before[1]
                self.completion_tokens += stats.completion_tokens - before[2]

    def report(self) -> dict[str, Any]:
        return {
            "requests": self.requests,
            "cache_hits": self.cache_hits,
            "errors": self.errors,
            "seconds": round(self.seconds, 2),
            # tokens of the requests sent in THIS run; cached answers cost nothing
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
        }


# ============================================================================ running


def _action_set(actions: str | list[Any]) -> list[str]:
    """'COEXIST+SUPERSEDE' or [Action...] -> sorted unique action names."""
    names = actions.split("+") if isinstance(actions, str) else [str(a) for a in actions]
    return sorted(set(names))


def run_case(
    case: Case,
    embedder: Any,
    meters: dict[str, Meter] | None,
    grader: Meter | None,
    extract: bool,
) -> dict[str, Any]:
    ingest_llm = meters["ingest"] if meters else None
    mesh = MemoryMesh(
        InMemoryStore(),
        judge=LLMJudge(ingest_llm) if ingest_llm else None,
        llm=ingest_llm,
        clock=lambda: EVAL_NOW,
    )

    steps_out = []
    for step in case.steps:
        source = step.source.model_copy(update={"raw_snippet": step.text})
        started = time.perf_counter()
        error = ""
        try:
            if extract:
                result = mesh.ingest_text(step.text, source, step.observed_at)
            else:
                result = mesh.ingest(step.facts, source, step.observed_at)
            actual = [_action_set(o.actions) for o in result.outcomes]
            flagged = len(result.flagged)
        except ExtractionError as exc:
            actual, flagged, error = [], 0, str(exc)
        seconds = time.perf_counter() - started
        expected = [_action_set(a) for a in step.expect_actions]
        matches = [i < len(actual) and actual[i] == e for i, e in enumerate(expected)]
        steps_out.append(
            {
                "text": step.text,
                "expected": ["+".join(e) for e in expected],
                "actual": ["+".join(a) for a in actual],
                "matches": matches,
                "extra_facts": max(len(actual) - len(expected), 0),
                "expect_flagged": step.expect_flagged,
                "flagged": flagged,
                "seconds": round(seconds, 4),
                "error": error,
            }
        )

    retriever = Retriever(mesh, embedder, meters["answer"] if meters else None)
    baseline = NaiveRAG(mesh.store, embedder, meters["baseline"] if meters else None)
    questions_out = []
    for q in case.questions:
        started = time.perf_counter()
        mm = retriever.query(q.question)
        mm_seconds = time.perf_counter() - started
        started = time.perf_counter()
        base = baseline.query(q.question, EVAL_NOW)
        base_seconds = time.perf_counter() - started
        questions_out.append(
            {
                "question": q.question,
                "type": q.type,
                "has_stale": bool(q.stale) or q.type == "uncertain",
                "has_wrong": bool(q.wrong),
                "memorymesh": {
                    "answer": mm.answer,
                    "answered_by": mm.answered_by,
                    "cited": mm.cited,
                    "warnings": sorted({w.kind for w in mm.warnings}),
                    "seconds": round(mm_seconds, 3),
                    **grade(q, mm.answer, grader),
                },
                "baseline": {
                    "answer": base.answer,
                    "answered_by": base.answered_by,
                    "cited": base.cited,
                    "seconds": round(base_seconds, 3),
                    **grade(q, base.answer, grader),
                },
            }
        )
    return {
        "id": case.id,
        "category": case.category,
        "description": case.description,
        "steps": steps_out,
        "questions": questions_out,
    }


# ============================================================================ metrics


def _rate(part: int, whole: int) -> float | None:
    return round(part / whole, 4) if whole else None


def summarize(cases: list[dict[str, Any]]) -> dict[str, Any]:
    # --- engine: resolution actions and dependency propagation
    by_action: dict[str, list[bool]] = defaultdict(list)
    for case in cases:
        for step in case["steps"]:
            for expected, ok in zip(step["expected"], step["matches"], strict=True):
                by_action[expected].append(ok)
    all_actions = [ok for oks in by_action.values() for ok in oks]
    prop = [
        s["flagged"] == s["expect_flagged"]
        for c in cases
        for s in c["steps"]
        if s["expect_flagged"] is not None
    ]
    n_steps = sum(len(c["steps"]) for c in cases)
    n_facts = len(all_actions)
    ingest_seconds = sum(s["seconds"] for c in cases for s in c["steps"])
    engine = {
        "facts": n_facts,
        "action_accuracy": _rate(sum(all_actions), n_facts),
        "action_correct": sum(all_actions),
        "per_action": {
            a: {
                "n": len(oks),
                "correct": sum(oks),
                "accuracy": _rate(sum(oks), len(oks)),
            }
            for a, oks in sorted(by_action.items())
        },
        "propagation_accuracy": _rate(sum(prop), len(prop)),
        "propagation_checks": len(prop),
        "extra_facts": sum(s["extra_facts"] for c in cases for s in c["steps"]),
        "avg_ingest_ms_per_step": round(1000 * ingest_seconds / n_steps, 2) if n_steps else None,
    }

    # --- QA, per system
    systems = {}
    for name in ("memorymesh", "baseline"):
        rows = [(q, q[name]) for c in cases for q in c["questions"]]
        verdicts = Counter(r["verdict"] for _, r in rows)
        by_type = {}
        for qtype in ("current", "as_of", "context", "conflict", "list", "uncertain"):
            typed = [r for q, r in rows if q["type"] == qtype]
            ok = sum(r["verdict"] == "correct" for r in typed)
            by_type[qtype] = {
                "n": len(typed),
                "correct": ok,
                "accuracy": _rate(ok, len(typed)),
            }
        stale_pool = [r for q, r in rows if q["has_stale"]]
        wrong_pool = [r for q, r in rows if q["has_wrong"]]
        systems[name] = {
            "questions": len(rows),
            "accuracy": _rate(verdicts["correct"], len(rows)),
            "verdicts": dict(verdicts),
            "by_type": by_type,
            # share of questions with an outdated alternative where the answer used it
            "stale_answer_rate": _rate(
                sum(r["verdict"] == "stale" for r in stale_pool), len(stale_pool)
            ),
            "stale_pool": len(stale_pool),
            # share of questions with a rumor / other-context value where the answer used it
            "wrong_answer_rate": _rate(
                sum(r["verdict"] == "wrong" for r in wrong_pool), len(wrong_pool)
            ),
            "wrong_pool": len(wrong_pool),
            "avg_query_seconds": round(sum(r["seconds"] for _, r in rows) / len(rows), 3)
            if rows
            else None,
            "answered_by": dict(Counter(r["answered_by"] for _, r in rows)),
            "graded_by": dict(Counter(r["graded_by"] for _, r in rows)),
        }
    return {"engine": engine, **systems}


# ============================================================================ main


def _git(*args: str) -> str:
    try:
        return subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _pct(x: float | None) -> str:
    return "  n/a" if x is None else f"{100 * x:5.1f}%"


def _row(label: str, left: str, right: str) -> None:
    print(f"{label:<24}{left:>12}{right:>12}")


def print_summary(metrics: dict[str, Any]) -> None:
    e = metrics["engine"]
    actions = f"{_pct(e['action_accuracy'])} ({e['action_correct']}/{e['facts']})"
    print()
    print(f"Resolution actions: {actions}")
    for action, row in e["per_action"].items():
        print(f"  {action:<20} {row['correct']}/{row['n']}")
    prop = f"{_pct(e['propagation_accuracy'])} ({e['propagation_checks']} checks)"
    print(f"Dependency propagation: {prop}")

    mm, base = metrics["memorymesh"], metrics["baseline"]
    print()
    _row("", "MemoryMesh", "Naive RAG")
    _row("QA accuracy", _pct(mm["accuracy"]), _pct(base["accuracy"]))
    for qtype, row in mm["by_type"].items():
        if row["n"]:
            label = f"  {qtype} (n={row['n']})"
            _row(label, _pct(row["accuracy"]), _pct(base["by_type"][qtype]["accuracy"]))
    _row("Stale-answer rate", _pct(mm["stale_answer_rate"]), _pct(base["stale_answer_rate"]))
    _row("Wrong-answer rate", _pct(mm["wrong_answer_rate"]), _pct(base["wrong_answer_rate"]))
    _row("Avg query seconds", str(mm["avg_query_seconds"]), str(base["avg_query_seconds"]))


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--cases", nargs="*", default=[], help="only case ids starting with these")
    parser.add_argument("--no-llm", action="store_true", help="smoke run without any LLM call")
    parser.add_argument("--extract", action="store_true", help="extract facts from raw text (LLM)")
    parser.add_argument("--no-save", action="store_true", help="print only, write no results file")
    args = parser.parse_args()

    cases = [c for c in load_cases() if not args.cases or c.id.startswith(tuple(args.cases))]
    settings = get_settings()
    embedder = create_embedder(settings)
    meters: dict[str, Meter] | None = None
    grader: Meter | None = None
    if not args.no_llm:
        # Patient client: the free tier allows 8,000 tokens per minute, so 429s are expected
        llm = GroqClient(
            settings.groq_api_key,
            settings.groq_model,
            timeout=60,
            cache_dir=ROOT / ".cache" / "llm",
            max_retries=8,
            max_wait=60,
        )
        meters = {name: Meter(llm) for name in ("ingest", "answer", "baseline")}
        grader = Meter(llm)
    if args.extract and meters is None:
        parser.error("--extract needs the LLM")

    started = time.perf_counter()
    results = []
    for i, case in enumerate(cases, 1):
        print(f"[{i}/{len(cases)}] {case.id}", flush=True)
        results.append(run_case(case, embedder, meters, grader, args.extract))
    metrics = summarize(results)
    if meters:
        steps = sum(len(c["steps"]) for c in results)
        metrics["llm"] = {
            **{name: m.report() for name, m in meters.items()},
            "grader": grader.report() if grader else None,
            "requests_per_ingest": round(meters["ingest"].requests / steps, 3) if steps else None,
        }
        # Cached answers return in milliseconds: then query times say nothing about the LLM
        answers = meters["answer"].requests + meters["baseline"].requests
        cached = meters["answer"].cache_hits + meters["baseline"].cache_hits
        metrics["llm"]["answers_from_cache"] = _rate(cached, answers)
        if answers and cached / answers > 0.1:
            metrics["llm"]["latency_note"] = (
                f"{cached}/{answers} answers came from the disk cache: "
                "avg_query_seconds is NOT LLM latency"
            )
            print()
            print(f"Note: {metrics['llm']['latency_note']}")

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    report = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "git_commit": _git("rev-parse", "--short", "HEAD"),
        # uncommitted changes to tracked code (earlier results files do not count)
        "git_dirty": bool(
            _git("status", "--porcelain", "--untracked-files=no", "--", "backend", "eval")
        ),
        "config": {
            "mode": "extract" if args.extract else "structured",
            "llm": None if args.no_llm else settings.groq_model,
            "grader": "rules first; LLM grader (same model) only for mixed answers and "
            "'uncertain' questions"
            if not args.no_llm
            else "rules only (mixed and uncertain answers left ungraded)",
            "embedder": embedder.name,
            "store": "in-memory (same engine code as the Neo4j store)",
            "eval_now": EVAL_NOW.isoformat(),
            "cases_file": str(CASES_FILE.relative_to(ROOT)),
            "cases": len(results),
            "questions": sum(len(c["questions"]) for c in results),
            "case_filter": args.cases,
            "seconds": round(time.perf_counter() - started, 1),
        },
        "metrics": metrics,
        "cases": results,
    }
    print_summary(metrics)
    if not args.no_save:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        suffix = "-smoke" if args.no_llm else ""
        path = RESULTS_DIR / f"{run_id}{suffix}.json"
        path.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"\nSaved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
