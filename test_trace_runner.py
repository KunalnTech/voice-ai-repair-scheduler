import pytest
from langsmith.utils import LangSmithError

from trace_langsmith import check_connection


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
