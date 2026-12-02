import json

from app.judge import LLMJudge
from app.llm import LLMError
from app.models import Action, DecidedBy, FactStatus, SourceType
from app.pipeline import MemoryMesh
from app.store.memory_store import InMemoryStore
from tests.fakes import FakeLLM
from tests.helpers import NOW, day, draft, source


def _same_day_os_contradiction(llm):
    """Two credible sources, same date, different OS: no rule can decide -> judge."""
    mesh = MemoryMesh(InMemoryStore(), judge=LLMJudge(llm), clock=lambda: NOW)
    mesh.ingest(
        [draft("prod-server-01", "runs_os", "Ubuntu 22.04", when=day(2026, 5, 1))],
        source("cmdb", 0.9),
    )
    out = mesh.ingest(
        [draft("prod-server-01", "runs_os", "Debian 12", when=day(2026, 5, 1))],
        source("ops-chat", 0.8, SourceType.CHAT),
    ).outcomes[0]
    return mesh, out


def test_judge_receives_both_facts_and_its_verdict_is_applied():
    llm = FakeLLM({"action": "SUPERSEDE", "reason": "the migration finished", "confidence": 0.7})
    mesh, out = _same_day_os_contradiction(llm)

    case = json.loads(llm.prompts[0][1])
    assert case["existing_fact"]["value"] == "Ubuntu 22.04"
    assert case["new_fact"] == {
        "value": "Debian 12",
        "context": {},
        "valid_from": "2026-05-01",
        "source_trust": 0.8,
    }
    assert case["property_holds_one_value_at_a_time"] is True

    assert out.actions == [Action.SUPERSEDE]
    assert out.log[0].decided_by == DecidedBy.LLM
    assert out.log[0].reason == "LLM judge: the migration finished"


def test_llm_outage_falls_back_to_conflict():
    mesh, out = _same_day_os_contradiction(FakeLLM(LLMError("no answer within 20s")))
    assert out.actions == [Action.CONFLICT]
    assert "LLM judge failed (LLMError)" in out.log[0].reason
    assert out.fact.status == FactStatus.CONFLICTED
    assert len(mesh.store.list_conflicts()) == 1


def test_invented_action_falls_back_to_conflict():
    _, out = _same_day_os_contradiction(
        FakeLLM({"action": "MERGE", "reason": "?", "confidence": 1})
    )
    assert out.actions == [Action.CONFLICT]


def test_judge_is_not_called_when_a_rule_decides():
    llm = FakeLLM()
    mesh = MemoryMesh(InMemoryStore(), judge=LLMJudge(llm), clock=lambda: NOW)
    mesh.ingest([draft("prod-server-01", "runs_os", "Ubuntu", when=day(2026, 1, 1))], source())
    mesh.ingest([draft("prod-server-01", "runs_os", "Debian", when=day(2026, 6, 1))], source())
    assert llm.prompts == []  # SUPERSEDE came from the time rule, zero LLM calls
