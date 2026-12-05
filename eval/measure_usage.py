"""Token usage and end-to-end latency for a few demo scenarios, measured with real LLM calls.

Usage, from the repository root:
    python eval/measure_usage.py                       # scenarios 1, 3 and 4
    python eval/measure_usage.py --scenarios late-history

For each scenario, on a fresh in-memory store:
1. Every input goes through the full ingest path from RAW TEXT: LLM fact extraction, the
   rule-based resolution engine (LLM judge only if a case is ambiguous), the graph write and
   dependency propagation.
2. Every demo question is asked: question parsing, retrieval, and the cited LLM answer.

The LLM disk cache is OFF here, so every request really goes to Groq and the token counts and
latencies are real. Token counts are the ones the API reports (completion tokens include the
model's hidden reasoning tokens). Results go to eval/results/usage-<timestamp>.json; numbers in
the slides and the README must be copied from those files (CLAUDE.md rule 5).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from app.config import get_settings  # noqa: E402
from app.demo import load_scenarios  # noqa: E402
from app.embeddings import create_embedder  # noqa: E402
from app.extraction import ExtractionError  # noqa: E402
from app.judge import LLMJudge  # noqa: E402
from app.llm import GroqClient  # noqa: E402
from app.pipeline import MemoryMesh  # noqa: E402
from app.retrieval import Retriever  # noqa: E402
from app.store.memory_store import InMemoryStore  # noqa: E402
from run_eval import Meter  # noqa: E402  (same per-part LLM counters as the eval)

NOW = datetime(2026, 12, 5, 12, tzinfo=UTC)  # fixed "today", like the eval
RESULTS_DIR = ROOT / "eval" / "results"
DEFAULT = ["server-upgrade", "low-trust-rumor", "unresolvable-conflict"]


def measure(scenario: Any, client: GroqClient, embedder: Any) -> dict[str, Any]:
    ingest_llm = Meter(client)
    answer_llm = Meter(client)
    mesh = MemoryMesh(
        InMemoryStore(), judge=LLMJudge(ingest_llm), llm=ingest_llm, clock=lambda: NOW
    )
    retriever = Retriever(mesh, embedder, answer_llm)

    steps = []
    ingest_started = time.perf_counter()
    for st in scenario.steps:
        started = time.perf_counter()
        try:
            result = mesh.ingest_text(st.text, st.source, st.observed_at)
            actions = ["+".join(sorted({str(a) for a in o.actions})) for o in result.outcomes]
            error = ""
        except ExtractionError as exc:
            actions, error = [], str(exc)
        steps.append(
            {
                "text": st.text,
                "expected": st.expect,
                "actual": actions,
                "seconds": round(time.perf_counter() - started, 3),
                "error": error,
            }
        )
    ingest_seconds = time.perf_counter() - ingest_started

    questions = []
    for q in scenario.questions:
        started = time.perf_counter()
        r = retriever.query(q.question, q.as_of)
        questions.append(
            {
                "question": q.question,
                "answer": r.answer,
                "answered_by": r.answered_by,
                "cited": r.cited,
                "warnings": sorted({w.kind for w in r.warnings}),
                "seconds": round(time.perf_counter() - started, 3),
            }
        )

    ing, ans = ingest_llm.report(), answer_llm.report()
    return {
        "id": scenario.id,
        "title": scenario.title,
        "inputs": len(steps),
        "questions": len(questions),
        "ingest": {
            **ing,
            "total_tokens": ing["prompt_tokens"] + ing["completion_tokens"],
            "seconds_total": round(ingest_seconds, 2),
            "seconds_per_input": round(ingest_seconds / max(len(steps), 1), 2),
            "actions_as_expected": sum(s["actual"] == s["expected"] for s in steps),
        },
        "answer": {
            **ans,
            "total_tokens": ans["prompt_tokens"] + ans["completion_tokens"],
            "seconds_per_question": round(
                sum(q["seconds"] for q in questions) / max(len(questions), 1), 2
            ),
        },
        "total_tokens": ing["prompt_tokens"]
        + ing["completion_tokens"]
        + ans["prompt_tokens"]
        + ans["completion_tokens"],
        "steps": steps,
        "answers": questions,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scenarios", nargs="*", default=DEFAULT)
    # Groq's free tier limits tokens per minute; without a pause the third scenario got HTTP 429
    parser.add_argument("--pause", type=float, default=65.0, help="seconds between scenarios")
    args = parser.parse_args()

    settings = get_settings()
    client = GroqClient(
        settings.groq_api_key, settings.groq_model, settings.llm_timeout_seconds, cache_dir=None
    )
    embedder = create_embedder(settings)
    embedder.embed(["warm-up"])  # load the embedding model before timing anything

    scenarios = load_scenarios()
    results = []
    for i, sid in enumerate(args.scenarios):
        if i:
            time.sleep(args.pause)
        results.append(measure(scenarios[sid], client, embedder))

    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, cwd=ROOT
    )
    out = {
        "run_id": run_id,
        "created_at": datetime.now(UTC).isoformat(),
        "git_commit": commit.stdout.strip(),
        "config": {
            "llm": settings.groq_model,
            "llm_cache": "off (every request sent to Groq)",
            "embedder": embedder.name,
            "store": "in-memory (same engine code as the Neo4j store)",
            "machine": "developer laptop, CPU only; the LLM runs on Groq's servers",
            "pause_between_scenarios_s": args.pause,
        },
        "scenarios": results,
    }
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    path = RESULTS_DIR / f"usage-{run_id}.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")

    header = (
        "scenario",
        "inputs",
        "ingest tok",
        "s/input",
        "questions",
        "answer tok",
        "s/question",
    )
    print("{:26} {:>6} {:>10} {:>8} {:>9} {:>10} {:>10}".format(*header))
    for r in results:
        ing, ans = r["ingest"], r["answer"]
        row = (r["id"], r["inputs"], ing["total_tokens"], ing["seconds_per_input"])
        row += (r["questions"], ans["total_tokens"], ans["seconds_per_question"])
        print("{:26} {:>6} {:>10} {:>8} {:>9} {:>10} {:>10}".format(*row))
    print(f"saved {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
