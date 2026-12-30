import pytest
from langsmith.utils import LangSmithError

from trace_langsmith import check_connection, offline_model_settings


def test_denied_connection_stops_before_tracing():
    class DeniedClient:
        def list_projects(self, limit):
            raise LangSmithError("403 Forbidden")

    with pytest.raises(SystemExit, match="LangSmith denied access"):
        check_connection(DeniedClient())


def test_connection_accepts_empty_project_list():
    class EmptyClient:
        def list_projects(self, limit):
            return iter([])

    check_connection(EmptyClient())


def test_trace_examples_restore_selected_provider(monkeypatch):
    import os

    monkeypatch.setenv("REPAIR_PROVIDER", "gemini")
    monkeypatch.setenv("REPAIR_MODEL", "test-model")
    monkeypatch.setenv("GEMINI_API_KEY", "test-only")
    with offline_model_settings():
        assert all(key not in os.environ for key in
                   ("REPAIR_PROVIDER", "REPAIR_MODEL", "GEMINI_API_KEY"))
    assert os.environ["REPAIR_PROVIDER"] == "gemini"
    assert os.environ["REPAIR_MODEL"] == "test-model"
    assert os.environ["GEMINI_API_KEY"] == "test-only"
