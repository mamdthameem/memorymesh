from app.config import Settings, get_settings
from app.store.base import MemoryStore
from app.store.memory_store import InMemoryStore
from app.store.neo4j_connection import create_neo4j_driver
from app.store.neo4j_store import Neo4jStore


def create_store(settings: Settings | None = None) -> MemoryStore:
    """Neo4j when it is configured, otherwise the in-memory store (handy for local dev)."""
    s = settings or get_settings()
    if s.neo4j_uri:
        return Neo4jStore(
            create_neo4j_driver(s), database=s.neo4j_database, namespace=s.neo4j_namespace
        )
    return InMemoryStore()


__all__ = ["InMemoryStore", "MemoryStore", "Neo4jStore", "create_store"]
