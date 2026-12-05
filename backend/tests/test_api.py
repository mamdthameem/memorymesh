"""HTTP API end to end, on an in-memory store with a lexical embedder and no LLM."""

import pytest
from fastapi.testclient import TestClient

from app.embeddings import LexicalEmbedder
from app.main import create_app
from app.pipeline import MemoryMesh
from app.store.memory_store import InMemoryStore
from tests.helpers import NOW


@pytest.fixture
def client():
    mesh = MemoryMesh(InMemoryStore(), clock=lambda: NOW)
    with TestClient(create_app(mesh=mesh, embedder=LexicalEmbedder())) as c:
        yield c


@pytest.fixture
def loaded(client):
    r = client.post("/demo/load/all")
    assert r.status_code == 200
    return client


def test_health(client):
    body = client.get("/health").json()
    assert body["status"] == "ok" and body["store"] == "InMemoryStore" and body["llm"] is None
    assert client.get("/").json()["docs"] == "/docs"


def test_demo_load_all_reports_expected_actions(client):
    body = client.post("/demo/load/all").json()
    assert body["loaded"][0] == "server-upgrade" and len(body["loaded"]) == 6
    assert all(step["ok"] for s in body["report"] for step in s["steps"])
    assert client.post("/demo/load/nope").status_code == 404
    assert len(client.get("/demo/scenarios").json()) == 6


def test_scenario_entities_match_what_loading_stores(client):
    """The UI tells which scenarios are loaded by looking for these names in the graph."""
    listed = {s["id"]: s for s in client.get("/demo/scenarios").json()}
    # normalized the way the memory stores it, not "billing-lib v2" as written in the JSON
    assert "billing-lib-v2" in listed["server-upgrade"]["entities"]
    assert listed["time-travel"]["entities"] == []  # uses scenario 1's data
    assert listed["time-travel"]["requires"] == ["server-upgrade"]
    for scenario_id, scenario in listed.items():
        client.post(f"/demo/load/{scenario_id}")  # wipes the memory first
        stored = {e["name"] for e in client.get("/entities").json() if e["fact_count"]}
        expected = set(scenario["entities"])
        for required in scenario["requires"]:
            expected |= set(listed[required]["entities"])
        assert stored == expected, scenario_id


def test_scenarios_carry_the_guide_text(client):
    """The UI's demo guide shows, per story, what to look for and each input's source and trust."""
    for scenario in client.get("/demo/scenarios").json():
        assert scenario["look_for"].strip(), scenario["id"]
        for step in scenario["steps"]:
            assert 0 <= step["trust"] <= 1 and step["source_type"]
    rumor = next(s for s in client.get("/demo/scenarios").json() if s["id"] == "low-trust-rumor")
    assert [st["trust"] for st in rumor["steps"]] == [0.95, 0.3]


def test_graph_fact_nodes_carry_context(loaded):
    nodes = [n["data"] for n in loaded.get("/graph").json()["nodes"] if n["data"]["kind"] == "fact"]
    contexts = {n["object"]: n["context"] for n in nodes if n["predicate"] == "runs_python_version"}
    assert contexts["3.11"] == {"env": "prod"} and contexts["3.12"] == {}


def test_facts_filters_and_detail(loaded):
    facts = loaded.get("/facts", params={"entity": "Prod Server 01"}).json()
    assert {f["object"] for f in facts} == {"3.10", "3.12"}
    march = loaded.get(
        "/facts", params={"entity": "prod-server-01", "as_of": "2026-03-15T00:00:00Z"}
    ).json()
    assert [f["object"] for f in march] == ["3.10"]

    old = next(f for f in facts if f["object"] == "3.10")
    detail = loaded.get(f"/facts/{old['short_id']}").json()
    assert detail["fact"]["status"] == "superseded"
    assert [h["object"] for h in detail["history"]] == ["3.10", "3.12"]
    assert detail["sources"][0]["name"] == "deploy-log"
    assert any(r["label"] == "superseded by" for r in detail["relations"])
    assert loaded.get("/facts/F999").status_code == 404


def test_timeline_and_entities(loaded):
    timeline = loaded.get("/entities/reporting-server/timeline").json()
    [runs_os] = timeline["predicates"]
    objects = [f["object"] for f in runs_os["versions"]]
    assert objects == ["Ubuntu 22.04", "Ubuntu 23.10", "Ubuntu 24.04"]
    names = {e["name"] for e in loaded.get("/entities").json()}
    assert {"prod-server-01", "payments-team", "meera"} <= names


def test_graph_as_of(loaded):
    g = loaded.get("/graph", params={"as_of": "2026-03-15T00:00:00Z"}).json()
    valid = {
        n["data"]["object"]: n["data"]["valid_at"]
        for n in g["nodes"]
        if n["data"]["kind"] == "fact" and n["data"]["predicate"] == "runs_python_version"
    }
    assert valid["3.12"] is False
    # each fact node carries its window, so the UI slider can re-check validity locally
    f12 = next(n["data"] for n in g["nodes"] if n["data"].get("object") == "3.12")
    assert f12["valid_from"].startswith("2026-06-14") and f12["valid_to"] is None
    assert {e["data"]["type"] for e in g["edges"]} >= {"HAS_FACT", "SUPERSEDES", "DEPENDS_ON"}
    assert g["range"]["min"].startswith("2026-01-10")


def test_conflict_inbox_resolve(loaded):
    open_ = loaded.get("/conflicts").json()
    assert len(open_) == 1
    conflict = open_[0]
    winner = conflict["facts"][1]["short_id"]
    r = loaded.post(f"/conflicts/{conflict['short_id']}/resolve", json={"winner_fact_id": winner})
    assert r.status_code == 200
    assert loaded.get("/conflicts").json() == []
    again = loaded.post(f"/conflicts/{conflict['id']}/resolve", json={"winner_fact_id": None})
    assert again.status_code == 409


def test_query_with_citations_and_compare(loaded):
    body = loaded.post(
        "/query",
        json={"question": "What Python version did prod-server-01 run in March?", "compare": True},
    ).json()
    assert "3.10" in body["answer"] and body["time_phrase"] == "in march"
    assert body["cited"] and body["facts"][0]["cited"]
    assert body["baseline"]["answered_by"] == "template" and body["baseline"]["chunks"]


def test_query_context_override(loaded):
    body = loaded.post(
        "/query",
        json={"question": "billing-service python version", "context": {"env": "staging"}},
    ).json()
    assert body["context"] == {"env": "staging"}
    assert [f["object"] for f in body["facts"] if f["subject"] == "billing-service"] == ["3.10"]


def test_ingest_structured_facts_and_log(client):
    payload = {
        "text": "inventory: cache-01 runs Redis 7",
        "facts": [{"subject": "cache-01", "predicate": "has_version", "object": "7"}],
        "source": {"type": "api", "name": "inventory", "trust": 0.9},
        "observed_at": "2026-05-01T00:00:00Z",
    }
    body = client.post("/ingest", json=payload).json()
    assert body["results"][0]["actions"] == ["NEW"]
    assert body["source"]["raw_snippet"] == "inventory: cache-01 runs Redis 7"
    payload["facts"][0]["object"] = "7.2"
    body = client.post("/ingest", json=payload).json()
    assert body["results"][0]["actions"] == ["REFINE"]
    log = client.get("/log").json()
    assert [e["action"] for e in log] == ["REFINE", "NEW"]  # newest first


def test_ingest_text_without_llm_is_a_clear_error(client):
    r = client.post(
        "/ingest", json={"text": "hello", "source": {"type": "chat", "name": "x", "trust": 0.5}}
    )
    assert r.status_code == 502 and "facts" in r.json()["detail"]
    assert (
        client.post(
            "/ingest", json={"source": {"type": "chat", "name": "x", "trust": 0.5}}
        ).status_code
        == 422
    )


def test_cors_allows_exact_origins_and_the_deploy_regex():
    from app.config import Settings

    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:5173",
        cors_origin_regex=r"^https://memorymesh[a-z0-9-]*\.vercel\.app$",
    )
    app = create_app(
        mesh=MemoryMesh(InMemoryStore()), embedder=LexicalEmbedder(), settings=settings
    )
    with TestClient(app) as c:

        def allowed(origin: str) -> bool:
            r = c.get("/health", headers={"Origin": origin})
            return r.headers.get("access-control-allow-origin") == origin

        assert allowed("http://localhost:5173")
        assert allowed("https://memorymesh.vercel.app")
        assert allowed("https://memorymesh-git-main-someone.vercel.app")  # preview deployments
        assert not allowed("https://evil.example.com")
        assert not allowed("https://memorymesh.vercel.app.evil.com")
