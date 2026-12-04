"""Every demo scenario (demo/scenarios/*.json) behaves exactly as its description says.

These tests run the real files the live demo loads, so the demo cannot silently drift.
"""

import pytest

from app.baseline import NaiveRAG
from app.demo import load_scenarios, plan, run_scenarios
from app.embeddings import LexicalEmbedder
from app.retrieval import Retriever

SCENARIOS = load_scenarios()


def test_all_six_scenarios_exist():
    assert len(SCENARIOS) == 6


@pytest.mark.parametrize("scenario_id", list(SCENARIOS))
def test_scenario_actions_and_answers(any_mesh, scenario_id):
    """Runs on both storage backends (Neo4j only with MEMORYMESH_NEO4J_TESTS=1)."""
    mesh = any_mesh
    report = run_scenarios(mesh, plan([scenario_id], SCENARIOS))
    for scenario in report:
        for step in scenario["steps"]:
            assert step["ok"], f"{scenario['id']}: {step['note']}: {step['actions']}"

    retriever = Retriever(mesh, LexicalEmbedder())  # no LLM: template answers
    for q in SCENARIOS[scenario_id].questions:
        result = retriever.query(q.question, q.as_of)
        if q.expect:
            assert q.expect.lower() in result.answer.lower(), (q.question, result.answer)
        if q.expect_warning:
            kinds = {w.kind for w in result.warnings}
            assert q.expect_warning in kinds, (q.question, kinds)


def test_upgrade_flags_the_dependent_library(mesh):
    report = run_scenarios(mesh, plan(["server-upgrade"], SCENARIOS))
    upgrade = report[0]["steps"][-1]
    assert upgrade["actions"] == ["SUPERSEDE"] and len(upgrade["flagged"]) == 1


def test_loading_everything_works_together(mesh):
    report = run_scenarios(mesh, plan(list(SCENARIOS), SCENARIOS))
    assert all(step["ok"] for s in report for step in s["steps"])
    assert len(mesh.store.list_conflicts(open_only=True)) == 1


def test_baseline_sees_raw_notes_only(mesh):
    run_scenarios(mesh, plan(["server-upgrade"], SCENARIOS))
    result = NaiveRAG(mesh.store, LexicalEmbedder()).query(
        "What Python version does prod-server-01 run?"
    )
    assert result.answered_by == "template"
    assert len(result.chunks) == 5  # baseline top-k over the 5 raw inputs
    assert all(c.text.startswith("(2026-") for c in result.chunks)
