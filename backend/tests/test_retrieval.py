"""Retrieval: question parsing, time filtering, citations and safe fallbacks."""

from datetime import UTC, datetime

from app.embeddings import LexicalEmbedder
from app.llm import LLMError
from app.models import Entity
from app.retrieval import (
    Retriever,
    find_context,
    find_entities,
    parse_time,
    split_citation_groups,
)
from tests.fakes import FakeLLM
from tests.helpers import NOW, day, draft, source


def test_parse_time_month_without_year_is_the_latest_past_one():
    moment, phrase = parse_time("What did prod-server-01 run in March?", NOW)
    assert moment == datetime(2026, 3, 15, 12, tzinfo=UTC)
    assert phrase == "in march"
    moment, _ = parse_time("as of December", datetime(2026, 11, 2, tzinfo=UTC))
    assert moment.year == 2025  # December 2026 has not started yet


def test_parse_time_other_forms():
    assert parse_time("state on 2026-06-20?", NOW)[0] == datetime(
        2026, 6, 20, 23, 59, 59, tzinfo=UTC
    )
    assert parse_time("on 3 March 2026", NOW)[0] == datetime(2026, 3, 3, 23, 59, 59, tzinfo=UTC)
    assert parse_time("before June", NOW)[0] == datetime(2026, 5, 31, 23, 59, 59, tzinfo=UTC)
    assert parse_time("two months ago", NOW)[0] == datetime(2026, 10, 2, 12, tzinfo=UTC)
    assert parse_time("What runs now?", NOW) == (None, "")
    assert parse_time("what may change?", NOW) == (None, "")  # "may" without a cue word


def test_entities_match_loosely_written_names_and_block_context_words():
    entities = [Entity(name="prod-server-01"), Entity(name="billing-lib-v2")]
    found, used = find_entities("Does billing-lib v2 still work on Prod Server 01?", entities)
    assert {e.name for e in found} == {"prod-server-01", "billing-lib-v2"}
    # "prod" is part of the server name, so it must not be read as the prod environment
    assert (
        find_context(
            "is prod-server-01 ok?",
            {"env": {"prod"}},
            find_entities("is prod-server-01 ok?", entities)[1],
        )
        is None
    )
    assert find_context("in production?", {"env": {"prod"}}, set()) == {"env": "prod"}


def _upgrade(mesh):
    mesh.ingest(
        [draft("prod-server-01", "runs_python_version", "3.10")], source(), day(2026, 1, 10)
    )
    mesh.ingest(
        [draft("prod-server-01", "runs_python_version", "3.12")],
        source("ops-chat", 0.8),
        day(2026, 6, 14),
    )


def test_as_of_query_returns_the_fact_valid_then(mesh):
    _upgrade(mesh)
    r = Retriever(mesh, LexicalEmbedder())
    then = r.query("What Python version did prod-server-01 run in March?")
    assert [h.fact.object for h in then.hits] == ["3.10"]
    assert "3.10" in then.answer and then.cited == ["F1"]
    assert [w.kind for w in then.warnings] == ["no_longer_current"]
    now = r.query("What Python version does prod-server-01 run now?")
    assert [h.fact.object for h in now.hits] == ["3.12"]
    assert now.answered_by == "template"


def test_llm_answer_keeps_only_real_citations(mesh):
    _upgrade(mesh)
    llm = FakeLLM({"answer": "It runs 3.12 [F2] (see also [F99]).", "cited": ["F2", "F99"]})
    result = Retriever(mesh, LexicalEmbedder(), llm).query("Python on prod-server-01?")
    assert result.answered_by == "llm"
    assert result.cited == ["F2"]
    assert "[F99]" not in result.answer and "[F2]" in result.answer
    system, user = llm.prompts[0]
    assert "ONLY" in system and "[F2]" in user and "[F1]" not in user  # F1 is not valid now


def test_grouped_citations_are_split_and_checked_one_by_one(mesh):
    assert split_citation_groups("x [F2, F3] y [F4;F5]", "F") == "x [F2][F3] y [F4][F5]"
    assert split_citation_groups("see [N1,N2]", "N") == "see [N1][N2]"
    _upgrade(mesh)
    llm = FakeLLM({"answer": "It runs 3.12 [F2,F99].", "cited": []})
    result = Retriever(mesh, LexicalEmbedder(), llm).query("Python on prod-server-01?")
    assert result.answer == "It runs 3.12 [F2]." and result.cited == ["F2"]


def test_llm_failure_falls_back_to_template(mesh):
    _upgrade(mesh)
    result = Retriever(mesh, LexicalEmbedder(), FakeLLM(LLMError("timeout"))).query(
        "Python on prod-server-01?"
    )
    assert result.answered_by == "template" and "3.12" in result.answer
    assert result.llm_error == "timeout"


def test_no_matching_memory(mesh):
    result = Retriever(mesh, LexicalEmbedder(), FakeLLM()).query("Who leads payments?")
    assert result.hits == [] and result.answered_by == "none"
