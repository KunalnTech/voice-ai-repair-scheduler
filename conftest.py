import pytest
from langsmith import tracing_context


@pytest.fixture(autouse=True)
def offline_tests(monkeypatch):
    monkeypatch.delenv("REPAIR_MODEL", raising=False)
    with tracing_context(enabled=False):
        yield
