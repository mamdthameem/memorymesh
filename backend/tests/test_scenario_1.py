"""Scenario 1 (canonical, CLAUDE.md 5.8) end to end, plus the scenario 6 time-travel checks.

prod-server-01 runs Python 3.10 (January, deploy log, trust 0.9)
billing-lib v2 works on prod-server-01, which depends on that 3.10 fact
staging-server-01 runs Python 3.10 (a different server: must stay untouched)
prod-server-01 runs Python 3.12 (June, ops chat, trust 0.8)
"""

from app.models import Action, FactRef, FactStatus, SourceType
from app.temporal import facts_as_of
from tests.helpers import NOW, day, draft, source

PY = "runs_python_version"


def test_server_upgrade_scenario(any_mesh):
    mesh = any_mesh
    deploy_log = source("deploy-log", 0.9, SourceType.SYSTEM_LOG)
    jan = mesh.ingest(
        [
            draft("prod-server-01", PY, "3.10"),
            draft(
                "billing-lib v2",
                "works on",
                "prod-server-01",
                object_type="entity",
                depends_on=[FactRef(subject="prod-server-01", predicate=PY)],
            ),
            draft("staging-server-01", PY, "3.10"),
        ],
        deploy_log,
        observed_at=day(2026, 1, 10),
    )
    py310, billing, staging = (o.fact for o in jan.outcomes)
    assert [o.actions for o in jan.outcomes] == [[Action.NEW]] * 3

    june = mesh.ingest(
        [draft("Prod Server 01", "python version", "3.12")],
        source("ops-chat", 0.8, SourceType.CHAT),
        observed_at=day(2026, 6, 15),
    )
    py312 = june.outcomes[0].fact
    store = mesh.store

    # The contradiction engine superseded the old version instead of duplicating it...
    assert june.outcomes[0].actions == [Action.SUPERSEDE]
    old = store.get_fact(py310.id)
    assert old.status == FactStatus.SUPERSEDED
    assert (old.valid_from, old.valid_to) == (day(2026, 1, 10), day(2026, 6, 15))
    assert py312.status == FactStatus.ACTIVE and py312.valid_to is None

    # ...dependency propagation flagged what relied on it...
    assert [f.id for f in june.flagged] == [billing.id]
    assert store.get_fact(billing.id).status == FactStatus.NEEDS_REVIEW

    # ...and the other server was left alone.
    assert store.get_fact(staging.id).status == FactStatus.ACTIVE

    # Scenario 6: time travel
    server = store.find_entity("prod-server-01")
    in_march = facts_as_of(store, day(2026, 3, 1), subject_id=server.id, predicate=PY)
    right_now = facts_as_of(store, NOW, subject_id=server.id, predicate=PY)
    assert [f.object for f in in_march] == ["3.10"]
    assert [f.object for f in right_now] == ["3.12"]

    # Every decision is in the trace
    assert [e.action for e in store.list_log()] == [
        Action.NEW,
        Action.NEW,
        Action.NEW,
        Action.SUPERSEDE,
    ]
