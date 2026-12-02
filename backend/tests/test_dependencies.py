import pytest

from app.models import FactRef, FactStatus
from tests.helpers import day, draft, source

PY = "runs_python_version"


def test_supersede_flags_dependents_with_a_reason(mesh):
    base = mesh.ingest([draft("prod-server-01", PY, "3.10", when=day(2026, 1, 1))], source())
    base_id = base.outcomes[0].fact.id
    lib = (
        mesh.ingest(
            [
                draft(
                    "billing-lib v2",
                    "works on",
                    "prod-server-01",
                    object_type="entity",
                    when=day(2026, 1, 2),
                    depends_on=[FactRef(fact_id=base_id)],
                )
            ],
            source(),
        )
        .outcomes[0]
        .fact
    )

    result = mesh.ingest([draft("prod-server-01", PY, "3.12", when=day(2026, 6, 1))], source())

    [flagged] = result.flagged
    assert flagged.id == lib.id
    assert flagged.status == FactStatus.NEEDS_REVIEW
    assert flagged.confidence == pytest.approx(0.9 * 0.8)  # one hop of decay
    assert "Depends on F1" in flagged.status_reason
    assert "Superseded by F3" in flagged.status_reason


def _chain(mesh, length):
    """F1 <- F2 <- F3 ... each fact depends on the previous one."""
    facts = [mesh.ingest([draft("svc-0", "has_status", "up")], source()).outcomes[0].fact]
    for i in range(1, length):
        ref = FactRef(fact_id=facts[-1].id)
        facts.append(
            mesh.ingest([draft(f"svc-{i}", "has_status", "up", depends_on=[ref])], source())
            .outcomes[0]
            .fact
        )
    return facts


def test_propagation_stops_at_max_depth(mesh):
    facts = _chain(mesh, 6)  # svc-0 plus 5 dependents in a line
    # An undated contradiction -> CONFLICT; the user then rejects svc-0's "up" fact.
    # Rejection in the inbox propagates exactly like a supersede does.
    mesh.ingest([draft("svc-0", "has_status", "down")], source("monitor", 0.9))
    [conflict] = mesh.store.list_conflicts()

    result = mesh.resolve_conflict(conflict.id, winner_fact_id=mesh.store.find_facts()[-1].id)

    flagged_ids = [f.id for f in result.flagged]
    assert flagged_ids == [facts[1].id, facts[2].id, facts[3].id]  # depth 3, nearest first
    confidences = [f.confidence for f in result.flagged]
    assert confidences == pytest.approx([0.9 * 0.8, 0.9 * 0.8**2, 0.9 * 0.8**3])
    assert "F3 → F2 → F1" in result.flagged[2].status_reason


def test_cycles_do_not_loop_forever(mesh):
    a = (
        mesh.ingest([draft("svc-a", "has_status", "up", when=day(2026, 1, 1))], source())
        .outcomes[0]
        .fact
    )
    b = (
        mesh.ingest(
            [draft("svc-b", "has_status", "up", depends_on=[FactRef(fact_id=a.id)])], source()
        )
        .outcomes[0]
        .fact
    )
    # make a depend on b as well -> cycle a <-> b
    mesh.ingest(
        [
            draft(
                "svc-a",
                "has_status",
                "up",
                when=day(2026, 1, 1),
                depends_on=[FactRef(fact_id=b.id)],
            )
        ],
        source(),
    )

    result = mesh.ingest([draft("svc-a", "has_status", "down", when=day(2026, 2, 1))], source())

    assert [f.id for f in result.flagged] == [b.id]


def test_depending_on_an_outdated_fact_is_flagged_immediately(mesh):
    mesh.ingest([draft("prod-server-01", PY, "3.10", when=day(2026, 1, 1))], source())
    mesh.ingest([draft("prod-server-01", PY, "3.12", when=day(2026, 6, 1))], source())

    lib = (
        mesh.ingest(
            [
                draft(
                    "billing-lib v2",
                    "works on",
                    "prod-server-01",
                    object_type="entity",
                    depends_on=[
                        FactRef(subject="Prod Server 01", predicate="python version", object="3.10")
                    ],
                )
            ],
            source(),
        )
        .outcomes[0]
        .fact
    )

    assert lib.status == FactStatus.NEEDS_REVIEW
    assert "already superseded" in lib.status_reason
