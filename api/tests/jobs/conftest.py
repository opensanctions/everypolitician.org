import pytest


@pytest.fixture
def roles() -> list[str]:
    """Jobs run as policy editors."""
    return ["policy-editor"]
