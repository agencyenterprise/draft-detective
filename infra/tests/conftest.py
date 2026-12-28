from typing import Any

import pytest

from tests.stack_build import build


@pytest.fixture(scope="session")
def resources() -> list[tuple[str, str, dict[str, Any]]]:
    return build()
