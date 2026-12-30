import pytest

from lib.services.storage import current
from tests.memory_storage import MemoryStorage


@pytest.fixture(autouse=True)
def storage(monkeypatch: pytest.MonkeyPatch) -> MemoryStorage:
    """An empty storage for each test. Nothing in it is on disk."""
    memory = MemoryStorage()
    monkeypatch.setattr(current, "_storage", memory)
    return memory
