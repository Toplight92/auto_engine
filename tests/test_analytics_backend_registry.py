import pytest

from app.core.analytics.backends import (
    AnalyticsBackendRegistry,
    BackendAvailability,
)
from app.core.analytics.router import AnalyticsRouter
from app.tools.implementations.data_analysis import execute_data_analysis


class FakeBackend:
    name = "fake_python"
    supported_operations = frozenset({"summary"})

    def __init__(self, available=True):
        self.available = available
        self.calls = []

    def availability(self):
        return BackendAvailability(
            available=self.available,
            reason="Python runtime is unavailable" if not self.available else "",
            missing_requirements=("python",) if not self.available else (),
        )

    def execute(self, operation, **kwargs):
        self.calls.append((operation, kwargs))
        return {"success": True, "operation": operation, "engine": self.name}


def test_registry_rejects_duplicate_backend_names():
    registry = AnalyticsBackendRegistry()
    registry.register(FakeBackend())

    with pytest.raises(ValueError, match="already registered"):
        registry.register(FakeBackend())


def test_registry_discovers_backend_by_operation():
    registry = AnalyticsBackendRegistry()
    backend = FakeBackend()
    registry.register(backend)

    assert registry.candidates("summary") == [backend]
    assert registry.candidates("trend") == []


def test_router_uses_available_backend_and_marks_selection():
    registry = AnalyticsBackendRegistry()
    backend = FakeBackend()
    registry.register(backend)

    result = AnalyticsRouter(registry).execute(
        operation="summary",
        field="revenue",
        data=[{"revenue": 12}],
    )

    assert result["success"] is True
    assert result["execution_backend"] == "fake_python"
    assert result["backend_available"] is True
    assert result["backend_selection"] == "automatic"
    assert backend.calls[0][0] == "summary"


def test_router_does_not_silently_fallback_from_explicit_backend():
    registry = AnalyticsBackendRegistry()
    backend = FakeBackend(available=False)
    registry.register(backend)

    with pytest.raises(RuntimeError, match="Python runtime is unavailable"):
        AnalyticsRouter(registry).execute(
            operation="summary",
            backend="fake_python",
        )


def test_router_rejects_unregistered_explicit_backend():
    with pytest.raises(ValueError, match="not registered"):
        AnalyticsRouter(AnalyticsBackendRegistry()).execute(
            operation="summary",
            backend="sql",
        )


def test_local_python_backend_is_selected_for_existing_operations():
    result = execute_data_analysis(
        operation="summary",
        data=[{"revenue": 10}, {"revenue": 20}],
        field="revenue",
    )

    assert result["success"] is True
    assert result["execution_backend"] == "local_python"
    assert result["backend_available"] is True
    assert result["mean"] == 15



def test_sql_backend_is_discoverable_but_reports_missing_configuration():
    from app.tools.implementations.data_analysis import analytics_backend_registry

    backend = analytics_backend_registry.get("sql")
    assert backend is not None
    availability = backend.availability()
    assert availability.available is False
    assert "connection factory" in availability.reason


def test_explicit_sql_request_reports_missing_connection_configuration():
    with pytest.raises(RuntimeError, match="No SQL connection factory is configured"):
        execute_data_analysis(
            operation="sql_query",
            backend="sql",
            sql="SELECT 1",
        )
