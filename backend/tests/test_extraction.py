import pytest

from app.extraction import ExtractionError, extract_facts, parse_facts
from app.llm import LLMError
from app.models import Action, FactStatus
from app.pipeline import MemoryMesh
from app.store.memory_store import InMemoryStore
from tests.fakes import FakeLLM
from tests.helpers import NOW, day, source

SCENARIO_TEXT = (
    "As of June 15, prod-server-01 runs Python 3.12. billing-lib v2 works on prod-server-01 "
    "because the server runs Python 3.12."
)


def _fact(**kw):
    base = {"subject": "prod-server-01", "predicate": "runs_python_version", "object": "3.12"}
    return {**base, **kw}


def test_parses_a_full_fact():
    [draft], dropped = parse_facts(
        {
            "facts": [
                _fact(
                    subject_type="server",
                    context={"env": "prod", "team": None},
                    valid_from="2026-06-15",
                    depends_on=[{"subject": "x", "predicate": "y", "object": 3}],
                )
            ]
        }
    )
    assert dropped == 0
    assert draft.subject == "prod-server-01" and draft.object == "3.12"
    assert draft.context == {"env": "prod"}
    assert draft.valid_from == day(2026, 6, 15)
    assert draft.depends_on[0].object == "3"


def test_malformed_facts_are_dropped_not_fatal():
    drafts, dropped = parse_facts(
        {
            "facts": [
                _fact(),
                {"subject": "no predicate or object"},
                _fact(object=""),
                "not even an object",
                _fact(valid_from="sometime soon", object_type="ENTITY"),
            ]
        }
    )
    assert dropped == 3
    assert drafts[1].valid_from is None  # unreadable date dropped, fact kept
    assert drafts[1].object_type == "entity"


def test_numbers_become_strings():
    [draft], _ = parse_facts({"facts": [_fact(object=3.12)]})
    assert draft.object == "3.12"


def test_answer_without_facts_list_is_an_error():
    with pytest.raises(ExtractionError):
        parse_facts({"something": "else"})


def test_prompt_lists_known_predicates_entities_and_date():
    llm = FakeLLM({"facts": []})
    extract_facts(llm, "hello", day(2026, 6, 15), known_entities=["prod-server-01"])
    _, user = llm.prompts[0]
    assert "runs_python_version (one value at a time)" in user
    assert "has_installed_package (many values)" in user
    assert "Known entities: prod-server-01" in user
    assert "Observation date: 2026-06-15" in user


def test_llm_failure_becomes_extraction_error():
    with pytest.raises(ExtractionError, match="timed out"):
        extract_facts(FakeLLM(LLMError("timed out")), "some text")


def test_empty_text_needs_no_llm_call():
    llm = FakeLLM()
    assert extract_facts(llm, "   ") == []
    assert llm.prompts == []


def test_ingest_text_end_to_end_with_same_message_dependency():
    """The dependency points at a fact from the SAME message: linked in the second pass."""
    llm = FakeLLM(
        {
            "facts": [
                _fact(
                    subject="billing-lib v2",
                    predicate="works_on",
                    object="prod-server-01",
                    object_type="entity",
                    depends_on=[
                        {
                            "subject": "prod-server-01",
                            "predicate": "python_version",
                            "object": "3.12",
                        }
                    ],
                ),
                _fact(valid_from="2026-06-15"),
            ]
        }
    )
    mesh = MemoryMesh(InMemoryStore(), llm=llm, clock=lambda: NOW)

    result = mesh.ingest_text(SCENARIO_TEXT, source("ops-chat", 0.8), observed_at=day(2026, 6, 20))

    lib, py = (o.fact for o in result.outcomes)
    assert [o.actions for o in result.outcomes] == [[Action.NEW], [Action.NEW]]
    assert py.valid_from == day(2026, 6, 15)  # the date from the text wins over observed_at
    assert lib.valid_from == day(2026, 6, 20)  # no date in the text -> observation date
    [edge] = mesh.store.get_edges(from_id=lib.id)
    assert edge.to_id == py.id
    assert result.source.raw_snippet.startswith("As of June 15")  # provenance keeps the words


def test_ingest_text_without_llm_is_a_clear_error(mesh):
    with pytest.raises(ExtractionError, match="structured facts"):
        mesh.ingest_text("anything", source())


def test_extracted_supersede_still_decided_by_rules():
    """The LLM only reads; deciding stays deterministic."""
    llm = FakeLLM(
        {"facts": [_fact(object="3.10", valid_from="2026-01-10")]},
        {"facts": [_fact(object="3.12", valid_from="2026-06-15")]},
    )
    mesh = MemoryMesh(InMemoryStore(), llm=llm, clock=lambda: NOW)
    first = mesh.ingest_text("Jan: 3.10", source()).outcomes[0].fact
    out = mesh.ingest_text("Jun: 3.12", source()).outcomes[0]

    assert out.actions == [Action.SUPERSEDE] and out.log[0].decided_by == "rule"
    assert mesh.store.get_fact(first.id).status == FactStatus.SUPERSEDED
