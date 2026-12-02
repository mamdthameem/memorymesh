import os
from uuid import uuid4

import pytest

from app.pipeline import MemoryMesh
from app.store.memory_store import InMemoryStore
from tests.helpers import NOW

# Neo4j tests talk to the real Aura database, so they are opt-in:
#   MEMORYMESH_NEO4J_TESTS=1 pytest
# They run in a random throwaway namespace and delete it afterwards: demo data is never touched.
NEO4J_TESTS = os.getenv("MEMORYMESH_NEO4J_TESTS") == "1"


@pytest.fixture
def mesh() -> MemoryMesh:
    """A fresh engine on an empty in-memory store, with a frozen clock and no LLM judge."""
    return MemoryMesh(InMemoryStore(), clock=lambda: NOW)


@pytest.fixture(scope="session")
def neo4j_driver():
    if not NEO4J_TESTS:
        pytest.skip("set MEMORYMESH_NEO4J_TESTS=1 to also run against Neo4j")
    from app.store.neo4j_connection import create_neo4j_driver

    driver = create_neo4j_driver()
    try:
        driver.verify_connectivity()  # fail once, fast, instead of retrying in every test
    except Exception as exc:
        driver.close()
        pytest.exit(f"Neo4j not reachable ({type(exc).__name__}); check internet / Aura", 1)
    yield driver
    driver.close()


@pytest.fixture(params=["memory", "neo4j"])
def any_store(request):
    """The same test runs once per storage backend."""
    if request.param == "memory":
        yield InMemoryStore()
        return
    from app.config import get_settings
    from app.store.neo4j_store import Neo4jStore

    driver = request.getfixturevalue("neo4j_driver")
    store = Neo4jStore(
        driver, database=get_settings().neo4j_database, namespace=f"test-{uuid4().hex[:8]}"
    )
    yield store
    store.reset()


@pytest.fixture
def any_mesh(any_store) -> MemoryMesh:
    return MemoryMesh(any_store, clock=lambda: NOW)
