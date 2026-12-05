"""The eval case file stays well-formed, and the grader's value matching behaves."""

import importlib.util
import sys
from pathlib import Path

import pytest

EVAL_SCRIPT = Path(__file__).resolve().parents[2] / "eval" / "run_eval.py"


@pytest.fixture(scope="module")
def run_eval():
    spec = importlib.util.spec_from_file_location("run_eval", EVAL_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["run_eval"] = module  # Pydantic resolves annotations through sys.modules
    spec.loader.exec_module(module)
    return module


def test_case_file_is_valid_and_covers_every_action(run_eval):
    cases = run_eval.load_cases()  # Pydantic validation of every line
    assert 30 <= len(cases) <= 50
    assert len({c.id for c in cases}) == len(cases)
    actions = {a for c in cases for s in c.steps for e in s.expect_actions for a in e.split("+")}
    expected = {"NEW", "DUPLICATE", "SUPERSEDE", "REFINE", "COEXIST", "CONFLICT", "REJECT"}
    assert expected | {"HISTORICAL"} <= actions
    types = {q.type for c in cases for q in c.questions}
    assert {"current", "as_of", "context", "conflict", "uncertain"} <= types


def test_value_matching_respects_version_boundaries(run_eval):
    assert run_eval.mentions("It runs Python 3.10.", "3.10")
    assert not run_eval.mentions("It runs Python 3.12", "3.1")
    assert not run_eval.mentions("It runs 3.10.4", "3.10")
    assert run_eval.mentions("prod_server-01 [F2]", "prod-server-01")
    # typographic characters LLMs write: non-breaking hyphen, narrow no-break space
    assert run_eval.mentions("hosted in eu\u2011west\u20111 [N1]", "eu-west-1")
    assert run_eval.mentions("owned by the apps\u2011team", "apps-team")
    assert run_eval.mentions("PostgreSQL\u202f15.4", "postgresql 15.4")


def test_rule_grading(run_eval):
    q = run_eval.Question(
        question="Python now?", type="current", expect=["3.12"], stale=["3.10"], wrong=["2.7"]
    )
    assert run_eval.grade(q, "3.12 [F2]", None)["verdict"] == "correct"
    assert run_eval.grade(q, "It runs 3.10", None)["verdict"] == "stale"
    assert run_eval.grade(q, "It runs 2.7", None)["verdict"] == "wrong"
    assert run_eval.grade(q, "I do not know", None)["verdict"] == "no_answer"
    mixed = run_eval.grade(q, "3.12 now, 3.10 before", None)
    assert mixed["verdict"] == "ungraded"  # needs the LLM grader, which is off here
    c = run_eval.Question(question="Who?", type="conflict", expect_all=["Meera", "Ravi"])
    assert run_eval.grade(c, "Sources disagree: Meera or Ravi", None)["verdict"] == "correct"
    assert run_eval.grade(c, "Meera", None)["verdict"] == "wrong"
