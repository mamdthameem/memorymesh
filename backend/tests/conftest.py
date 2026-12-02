import pytest

from app.pipeline import MemoryMesh
from app.store.memory_store import InMemoryStore
from tests.helpers import NOW


@pytest.fixture
def mesh() -> MemoryMesh:
    """A fresh engine on an empty in-memory store, with a frozen clock and no LLM judge."""
    return MemoryMesh(InMemoryStore(), clock=lambda: NOW)
