"""Demo scenarios (CLAUDE.md 5.8): synthetic, fictional data loaded from demo/scenarios/*.json.

Each step carries the raw text (kept as provenance and used by the naive-RAG baseline) AND the
facts already extracted from it, so loading a scenario never calls the LLM: the demo cannot
break because the LLM is slow. Each step also states the resolution actions we expect, so the
tests can prove that every scenario behaves as described.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.config import REPO_ROOT
from app.models import FactDraft, SourceInput
from app.pipeline import IngestResult, MemoryMesh

SCENARIO_DIR = REPO_ROOT / "demo" / "scenarios"


class DemoStep(BaseModel):
    note: str = ""  # what this step shows, for the UI
    text: str
    source: SourceInput
    observed_at: datetime | None = None
    facts: list[FactDraft]
    # expected action(s) per fact, e.g. ["SUPERSEDE"]; several for one fact: "COEXIST+SUPERSEDE"
    expect: list[str] = Field(default_factory=list)


class DemoQuestion(BaseModel):
    question: str
    as_of: datetime | None = None
    expect: str = ""  # a value the answer must contain
    expect_warning: str = ""  # a warning kind the answer must carry, e.g. "needs_review"


class Scenario(BaseModel):
    id: str
    order: int
    title: str
    description: str
    look_for: str = ""  # what a first-time visitor should notice in the UI
    requires: list[str] = Field(default_factory=list)  # scenarios whose data this one uses
    steps: list[DemoStep] = Field(default_factory=list)
    questions: list[DemoQuestion] = Field(default_factory=list)


def load_scenarios(directory: Path = SCENARIO_DIR) -> dict[str, Scenario]:
    scenarios = [
        Scenario.model_validate(json.loads(path.read_text(encoding="utf-8")))
        for path in sorted(directory.glob("*.json"))
    ]
    return {s.id: s for s in sorted(scenarios, key=lambda s: s.order)}


def plan(scenario_ids: list[str], scenarios: dict[str, Scenario]) -> list[Scenario]:
    """The scenarios to load, each once, with what they require loaded first."""
    ordered: list[Scenario] = []

    def visit(sid: str) -> None:
        if sid not in scenarios:
            raise KeyError(f"unknown scenario '{sid}'")
        if any(s.id == sid for s in ordered):
            return
        for required in scenarios[sid].requires:
            visit(required)
        ordered.append(scenarios[sid])

    for sid in scenario_ids:
        visit(sid)
    return ordered


def run_step(mesh: MemoryMesh, step: DemoStep) -> IngestResult:
    source = step.source
    if not source.raw_snippet:
        source = source.model_copy(update={"raw_snippet": step.text})
    return mesh.ingest(step.facts, source, step.observed_at)


def run_scenarios(mesh: MemoryMesh, to_load: list[Scenario]) -> list[dict[str, Any]]:
    """Ingest every step; report which actions happened vs which were expected."""
    report = []
    for scenario in to_load:
        steps = []
        for step in scenario.steps:
            result = run_step(mesh, step)
            # one entry per fact; several decisions for one fact are joined: "COEXIST+SUPERSEDE"
            actions = ["+".join(a.value for a in o.actions) for o in result.outcomes]
            steps.append(
                {
                    "note": step.note,
                    "source": step.source.name,
                    "actions": actions,
                    "expected": step.expect,
                    "ok": not step.expect or actions == step.expect,
                    "facts": [o.fact.short_id for o in result.outcomes],
                    "flagged": [f.short_id for f in result.flagged],
                }
            )
        report.append({"id": scenario.id, "title": scenario.title, "steps": steps})
    return report
