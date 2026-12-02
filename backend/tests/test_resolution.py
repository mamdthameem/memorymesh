"""One test (at least) per resolution action, through the full ingest pipeline."""

import pytest

from app.models import Action, DecidedBy, EdgeType, FactStatus, SourceType
from app.pipeline import MemoryMesh
from app.resolution import JudgeVerdict
from app.store.memory_store import InMemoryStore
from tests.helpers import NOW, day, draft, source

PY = "runs_python_version"


def ingest_one(mesh, d, src=None):
    """Ingest one draft and return its outcome."""
    return mesh.ingest([d], src or source()).outcomes[0]


# --------------------------------------------------------------------------- NEW


def test_first_fact_is_new_and_active(mesh):
    out = ingest_one(mesh, draft("prod-server-01", PY, "3.10", when=day(2026, 1, 10)))
    assert out.actions == [Action.NEW]
    assert out.fact.short_id == "F1"
    assert out.fact.status == FactStatus.ACTIVE
    assert out.fact.confidence == pytest.approx(0.9)  # = source trust
    assert out.fact.recorded_at == NOW


# --------------------------------------------------------------------------- DUPLICATE


def test_duplicate_merges_sources_and_raises_confidence(mesh):
    """Scenario 2: same fact from two sources -> one fact, two sources, higher confidence."""
    first = ingest_one(mesh, draft("prod-server-01", PY, "3.10"), source("deploy-log", 0.9))
    second = ingest_one(
        mesh, draft("Prod Server 01", "python version", "3.10"), source("cmdb", 0.8, SourceType.API)
    )

    assert second.actions == [Action.DUPLICATE]
    assert second.fact.id == first.fact.id
    assert len(second.fact.source_ids) == 2
    assert second.fact.confidence == pytest.approx(0.98)
    assert len(mesh.store.find_facts()) == 1


def test_less_specific_value_counts_as_agreement(mesh):
    ingest_one(mesh, draft("prod-server-01", PY, "3.12"))
    out = ingest_one(mesh, draft("prod-server-01", PY, "3"), source("chat", 0.6, SourceType.CHAT))
    assert out.actions == [Action.DUPLICATE]
    assert out.fact.object == "3.12"


# --------------------------------------------------------------------------- COEXIST


def test_coexist_when_contexts_differ(mesh):
    ingest_one(
        mesh, draft("payments-api", PY, "3.10", when=day(2026, 1, 1), context={"env": "staging"})
    )
    out = ingest_one(
        mesh, draft("payments-api", PY, "3.12", when=day(2026, 6, 1), context={"env": "prod"})
    )

    assert out.actions == [Action.COEXIST]
    assert {f.status for f in mesh.store.find_facts()} == {FactStatus.ACTIVE}


def test_coexist_for_multi_valued_predicate(mesh):
    ingest_one(mesh, draft("prod-server-01", "installed package", "numpy"))
    out = ingest_one(mesh, draft("prod-server-01", "installed package", "pandas"))
    assert out.actions == [Action.COEXIST]
    assert len(mesh.store.find_facts(statuses=[FactStatus.ACTIVE])) == 2


# --------------------------------------------------------------------------- SUPERSEDE


def test_newer_value_supersedes_and_keeps_history(mesh):
    old = ingest_one(mesh, draft("prod-server-01", PY, "3.10", when=day(2026, 1, 10)))
    new = ingest_one(
        mesh,
        draft("prod-server-01", PY, "3.12", when=day(2026, 6, 15)),
        source("ops-chat", 0.8, SourceType.CHAT),
    )

    assert new.actions == [Action.SUPERSEDE]
    previous = mesh.store.get_fact(old.fact.id)
    assert previous.status == FactStatus.SUPERSEDED
    assert previous.valid_to == day(2026, 6, 15)  # ends exactly where the new one starts
    assert new.fact.status == FactStatus.ACTIVE
    assert mesh.store.get_edges(EdgeType.SUPERSEDES, from_id=new.fact.id, to_id=old.fact.id)


def test_credible_source_is_never_auto_rejected(mesh):
    """A medium-trust source can still report a real change; only low trust gets rejected."""
    ingest_one(mesh, draft("prod-server-01", PY, "3.10", when=day(2026, 1, 1)), source("hr", 0.95))
    out = ingest_one(
        mesh,
        draft("prod-server-01", PY, "3.12", when=day(2026, 6, 1)),
        source("chat", 0.6, SourceType.CHAT),
    )
    assert out.actions == [Action.SUPERSEDE]


# --------------------------------------------------------------------------- HISTORICAL


def test_late_arriving_old_fact_becomes_history(mesh):
    """Scenario 5: the newer fact arrives first, the older one later."""
    current = ingest_one(mesh, draft("prod-server-01", PY, "3.12", when=day(2026, 6, 15)))
    late = ingest_one(mesh, draft("prod-server-01", PY, "3.10", when=day(2026, 1, 10)))

    assert late.actions == [Action.HISTORICAL]
    assert late.fact.status == FactStatus.SUPERSEDED
    assert late.fact.valid_to == day(2026, 6, 15)
    assert mesh.store.get_fact(current.fact.id).status == FactStatus.ACTIVE


def test_history_inserted_between_two_versions_fixes_the_timeline(mesh):
    jan = ingest_one(mesh, draft("prod-server-01", PY, "3.10", when=day(2026, 1, 1)))
    ingest_one(mesh, draft("prod-server-01", PY, "3.12", when=day(2026, 6, 1)))
    mar = ingest_one(mesh, draft("prod-server-01", PY, "3.11", when=day(2026, 3, 1)))

    assert mar.actions == [Action.HISTORICAL]
    assert mar.fact.valid_from == day(2026, 3, 1)
    assert mar.fact.valid_to == day(2026, 6, 1)
    assert mesh.store.get_fact(jan.fact.id).valid_to == day(2026, 3, 1)  # trimmed


def test_late_fact_confirming_a_past_version_is_a_duplicate(mesh):
    jan = ingest_one(mesh, draft("prod-server-01", PY, "3.10", when=day(2026, 1, 1)))
    ingest_one(mesh, draft("prod-server-01", PY, "3.12", when=day(2026, 6, 1)))
    out = ingest_one(
        mesh,
        draft("prod-server-01", PY, "3.10", when=day(2026, 3, 1)),
        source("audit", 0.7, SourceType.DOCUMENT),
    )

    assert out.actions == [Action.DUPLICATE]
    assert out.fact.id == jan.fact.id
    assert len(mesh.store.find_facts()) == 2


# --------------------------------------------------------------------------- REFINE


def test_more_specific_value_refines(mesh):
    vague = ingest_one(mesh, draft("prod-server-01", PY, "3", when=day(2026, 1, 1)))
    exact = ingest_one(mesh, draft("prod-server-01", PY, "3.12", when=day(2026, 2, 1)))

    assert exact.actions == [Action.REFINE]
    assert exact.fact.status == FactStatus.ACTIVE
    assert mesh.store.get_fact(vague.fact.id).status == FactStatus.SUPERSEDED
    assert mesh.store.get_edges(EdgeType.REFINES, from_id=exact.fact.id, to_id=vague.fact.id)


# --------------------------------------------------------------------------- REJECT


def test_low_trust_contradiction_is_rejected_but_kept(mesh):
    """Scenario 3: HR system says Meera; a low-trust chat rumour says Ravi."""
    meera = ingest_one(
        mesh,
        draft("Payments Team", "team lead", "Meera", when=day(2026, 3, 1)),
        source("hr-system", 0.95, SourceType.API),
    )
    ravi = ingest_one(
        mesh,
        draft("payments-team", "led_by", "Ravi", when=day(2026, 4, 1)),
        source("random-chat", 0.3, SourceType.CHAT),
    )

    assert ravi.actions == [Action.REJECT]
    assert ravi.fact.status == FactStatus.REJECTED
    assert ravi.fact.retracted_at == NOW
    assert "too low" in ravi.fact.status_reason
    unchanged = mesh.store.get_fact(meera.fact.id)
    assert unchanged.status == FactStatus.ACTIVE
    assert unchanged.confidence == pytest.approx(0.95)
    assert len(mesh.store.find_facts()) == 2  # nothing deleted


# --------------------------------------------------------------------------- CONFLICT


def test_undated_contradiction_between_credible_sources_is_a_conflict(mesh):
    """Scenario 4: equally trusted sources, no dates."""
    a = ingest_one(mesh, draft("payments-team", "team lead", "Meera"), source("wiki", 0.8))
    b = ingest_one(mesh, draft("payments-team", "team lead", "Arjun"), source("email", 0.8))

    assert b.actions == [Action.CONFLICT]
    first = mesh.store.get_fact(a.fact.id)
    assert first.status == b.fact.status == FactStatus.CONFLICTED
    assert first.confidence == pytest.approx(0.48)  # 0.8 * 0.6
    assert b.fact.confidence == pytest.approx(0.48)
    [conflict] = mesh.store.list_conflicts()
    assert conflict.fact_ids == [a.fact.id, b.fact.id]


def test_user_picks_a_winner_in_the_conflict_inbox(any_mesh):
    mesh = any_mesh
    a = ingest_one(mesh, draft("payments-team", "team lead", "Meera"), source("wiki", 0.8))
    b = ingest_one(mesh, draft("payments-team", "team lead", "Arjun"), source("email", 0.8))
    [conflict] = mesh.store.list_conflicts()

    result = mesh.resolve_conflict(conflict.short_id, winner_fact_id=a.fact.short_id)

    winner, loser = result.facts
    assert winner.status == FactStatus.ACTIVE and winner.confidence == pytest.approx(0.95)
    assert loser.status == FactStatus.REJECTED and loser.id == b.fact.id
    assert result.conflict.resolved_at == NOW
    assert mesh.store.list_conflicts() == []
    assert mesh.store.list_log()[-1].decided_by == DecidedBy.USER
    with pytest.raises(ValueError):
        mesh.resolve_conflict(conflict.id, winner_fact_id=a.fact.id)


def test_user_can_say_both_are_true(mesh):
    ingest_one(mesh, draft("payments-team", "team lead", "Meera"), source("wiki", 0.8))
    ingest_one(mesh, draft("payments-team", "team lead", "Arjun"), source("email", 0.8))
    [conflict] = mesh.store.list_conflicts()

    result = mesh.resolve_conflict(conflict.id)

    assert all(f.status == FactStatus.ACTIVE for f in result.facts)
    assert result.conflict.resolution == "coexist"


# --------------------------------------------------------------------------- LLM judge fallback


def _same_day_contradiction(mesh):
    ingest_one(mesh, draft("prod-server-01", "runs_os", "Ubuntu 22.04", when=day(2026, 5, 1)))
    return ingest_one(
        mesh,
        draft("prod-server-01", "runs_os", "Debian 12", when=day(2026, 5, 1)),
        source("ops-chat", 0.8, SourceType.CHAT),
    )


def test_ambiguous_case_goes_to_the_llm_judge():
    calls = []

    def judge(new, new_trust, candidate, spec):
        calls.append((new.object, candidate.object))
        return JudgeVerdict(
            action=Action.SUPERSEDE, reason="ops chat is the newer report", confidence=0.7
        )

    mesh = MemoryMesh(InMemoryStore(), judge=judge, clock=lambda: NOW)
    out = _same_day_contradiction(mesh)

    assert calls == [("Debian 12", "Ubuntu 22.04")]
    assert out.actions == [Action.SUPERSEDE]
    assert out.log[0].decided_by == DecidedBy.LLM
    assert out.log[0].confidence == pytest.approx(0.7)


def test_failing_llm_judge_falls_back_to_conflict():
    def broken_judge(*_):
        raise TimeoutError("LLM took too long")

    mesh = MemoryMesh(InMemoryStore(), judge=broken_judge, clock=lambda: NOW)
    out = _same_day_contradiction(mesh)

    assert out.actions == [Action.CONFLICT]
    assert "TimeoutError" in out.log[0].reason


def test_garbage_from_llm_judge_falls_back_to_conflict():
    mesh = MemoryMesh(InMemoryStore(), judge=lambda *_: {"action": "MAYBE"}, clock=lambda: NOW)
    assert _same_day_contradiction(mesh).actions == [Action.CONFLICT]


def test_without_a_judge_ambiguity_is_a_conflict(mesh):
    out = _same_day_contradiction(mesh)
    assert out.actions == [Action.CONFLICT]
    assert out.log[0].decided_by == DecidedBy.RULE
