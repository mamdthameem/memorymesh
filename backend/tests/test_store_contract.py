"""Every MemoryStore must behave the same. These tests run against each backend."""

from datetime import timedelta

import pytest

from app.models import (
    Action,
    Conflict,
    DecidedBy,
    Edge,
    EdgeType,
    Entity,
    Fact,
    FactStatus,
    ResolutionLog,
    Source,
    SourceType,
)
from tests.helpers import NOW, day


def _entity(store, name="prod-server-01", **kw):
    return store.add_entity(Entity(name=name, **kw))


def _source(store, name="deploy-log"):
    return store.add_source(Source(type=SourceType.SYSTEM_LOG, name=name, trust=0.9))


def _fact(store, subject, obj="3.10", source=None, **kw):
    return store.add_fact(
        Fact(
            subject_id=subject.id,
            predicate=kw.pop("predicate", "runs_python_version"),
            object=obj,
            confidence=0.9,
            source_ids=[source.id] if source else [],
            recorded_at=NOW,
            **kw,
        )
    )


def test_entities_round_trip_and_find_by_alias(any_store):
    e = _entity(any_store, aliases=["prod1"], type="server")
    assert any_store.get_entity(e.id) == e
    assert any_store.find_entity("prod-server-01").id == e.id
    assert any_store.find_entity("prod1").id == e.id
    assert any_store.find_entity("nope") is None
    e.type = "host"
    assert any_store.update_entity(e).type == "host"
    assert [x.name for x in any_store.list_entities()] == ["prod-server-01"]


def test_short_ids_are_sequential(any_store):
    e, s = _entity(any_store), _source(any_store)
    assert s.short_id == "S1"
    assert [x.short_id for x in any_store.list_sources()] == ["S1"]
    assert [_fact(any_store, e, str(i), s).short_id for i in range(3)] == ["F1", "F2", "F3"]


def test_fact_round_trip_keeps_every_field(any_store):
    e, s = _entity(any_store), _source(any_store)
    other = _entity(any_store, name="billing-lib")
    f = _fact(
        any_store,
        e,
        "3.10",
        s,
        context={"env": "prod"},
        valid_from=day(2026, 1, 10),
        valid_to=day(2026, 6, 15),
        object_type="entity",
        object_entity_id=other.id,
        status=FactStatus.SUPERSEDED,
        status_reason="Superseded by F9",
    )
    back = any_store.get_fact(f.id)
    assert back == f
    assert back.valid_from.utcoffset() == timedelta(0)  # still timezone-aware UTC
    assert any_store.get_fact(f.short_id).id == f.id  # lookup by short id


def test_update_is_required_to_change_stored_state(any_store):
    e = _entity(any_store)
    f = _fact(any_store, e)
    f.status = FactStatus.CONFLICTED  # changing the returned copy...
    assert any_store.get_fact(f.id).status == FactStatus.ACTIVE  # ...does nothing on its own
    f.valid_to = day(2026, 6, 1)
    any_store.update_fact(f)
    assert any_store.get_fact(f.id).status == FactStatus.CONFLICTED
    f.valid_to = None  # clearing a value must clear it in storage too
    assert any_store.update_fact(f).valid_to is None
    with pytest.raises(KeyError):
        any_store.update_fact(Fact(subject_id=e.id, predicate="x", object="y", confidence=1))


def test_find_facts_filters_and_keeps_recorded_order(any_store):
    a, b = _entity(any_store, "a"), _entity(any_store, "b")
    f1 = _fact(any_store, a, "1")
    _fact(any_store, b, "2")
    f3 = _fact(any_store, a, "3", predicate="runs_os", status=FactStatus.REJECTED)
    assert [f.id for f in any_store.find_facts(subject_id=a.id)] == [f1.id, f3.id]
    assert [f.object for f in any_store.find_facts(predicate="runs_python_version")] == ["1", "2"]
    assert [f.id for f in any_store.find_facts(statuses=[FactStatus.REJECTED])] == [f3.id]
    assert len(any_store.find_facts()) == 3


def test_edges_filter_by_type_and_direction(any_store):
    e = _entity(any_store)
    f1, f2, f3 = (_fact(any_store, e, str(i)) for i in range(3))
    any_store.add_edge(Edge(type=EdgeType.SUPERSEDES, from_id=f2.id, to_id=f1.id, created_at=NOW))
    any_store.add_edge(Edge(type=EdgeType.DEPENDS_ON, from_id=f3.id, to_id=f1.id, created_at=NOW))

    deps = any_store.get_edges(EdgeType.DEPENDS_ON, to_id=f1.id)
    assert [(x.from_id, x.to_id) for x in deps] == [(f3.id, f1.id)]
    assert [x.type for x in any_store.get_edges(to_id=f1.id)] == [
        EdgeType.SUPERSEDES,
        EdgeType.DEPENDS_ON,
    ]
    assert any_store.get_edges(from_id=f1.id) == []


def test_conflicts_open_and_resolved(any_store):
    e = _entity(any_store)
    f1, f2 = _fact(any_store, e, "a"), _fact(any_store, e, "b")
    c = any_store.add_conflict(Conflict(fact_ids=[f1.id, f2.id], reason="x", created_at=NOW))
    assert c.short_id == "C1"
    assert [x.id for x in any_store.list_conflicts()] == [c.id]
    c.resolved_at, c.resolution = NOW, "winner F1"
    any_store.update_conflict(c)
    assert any_store.list_conflicts() == []
    assert any_store.list_conflicts(open_only=False)[0].resolution == "winner F1"
    assert any_store.get_conflict("C1").id == c.id


def test_log_keeps_order(any_store):
    for action in (Action.NEW, Action.SUPERSEDE):
        any_store.add_log(
            ResolutionLog(action=action, reason="r", decided_by=DecidedBy.RULE, timestamp=NOW)
        )
    assert [x.action for x in any_store.list_log()] == [Action.NEW, Action.SUPERSEDE]


def test_reset_empties_the_store(any_store):
    e = _entity(any_store)
    _fact(any_store, e)
    any_store.reset()
    assert any_store.find_facts() == [] and any_store.list_entities() == []
    assert _fact(any_store, _entity(any_store)).short_id == "F1"  # counters restart too
