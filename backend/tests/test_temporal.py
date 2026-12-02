from app.temporal import facts_as_of
from tests.helpers import day, draft, source

PY = "runs_python_version"


def _values(facts):
    return sorted(f.object for f in facts)


def test_as_of_queries_follow_the_timeline(mesh):
    mesh.ingest([draft("prod-server-01", PY, "3.10", when=day(2026, 1, 10))], source())
    mesh.ingest([draft("prod-server-01", PY, "3.12", when=day(2026, 6, 15))], source())

    assert _values(facts_as_of(mesh.store, day(2025, 12, 1), predicate=PY)) == []
    assert _values(facts_as_of(mesh.store, day(2026, 3, 1), predicate=PY)) == ["3.10"]
    assert _values(facts_as_of(mesh.store, day(2026, 6, 15), predicate=PY)) == ["3.12"]
    assert _values(facts_as_of(mesh.store, day(2026, 12, 1), predicate=PY)) == ["3.12"]


def test_rejected_facts_are_never_valid(mesh):
    mesh.ingest(
        [draft("payments-team", "team lead", "Meera", when=day(2026, 1, 1))], source("hr", 0.95)
    )
    mesh.ingest(
        [draft("payments-team", "team lead", "Ravi", when=day(2026, 2, 1))], source("rumour", 0.3)
    )

    assert _values(facts_as_of(mesh.store, day(2026, 3, 1))) == ["Meera"]


def test_context_filter(mesh):
    mesh.ingest(
        [draft("payments-api", PY, "3.10", when=day(2026, 1, 1), context={"env": "staging"})],
        source(),
    )
    mesh.ingest(
        [draft("payments-api", PY, "3.12", when=day(2026, 1, 1), context={"env": "prod"})], source()
    )

    assert _values(facts_as_of(mesh.store, day(2026, 2, 1), context={"env": "prod"})) == ["3.12"]
    assert _values(facts_as_of(mesh.store, day(2026, 2, 1))) == ["3.10", "3.12"]
