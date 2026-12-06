import sqlite3

import pytest

from app.core.analytics.backends import AnalyticsBackendRegistry
from app.core.analytics.router import AnalyticsRouter
from app.core.analytics.sql import SQLAnalyticsBackend


def test_sql_backend_executes_parameterized_read_only_query():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE sales (region TEXT, amount INTEGER)"
    )
    connection.executemany(
        "INSERT INTO sales (region, amount) VALUES (?, ?)",
        [("Lagos", 100), ("Lagos", 150), ("Abuja", 80)],
    )

    backend = SQLAnalyticsBackend(lambda: connection, max_rows=10)
    result = backend.execute(
        "sql_query",
        sql=(
            "SELECT region, SUM(amount) AS total "
            "FROM sales WHERE region = ? GROUP BY region"
        ),
        parameters=("Lagos",),
    )

    assert result["success"] is True
    assert result["execution_mode"] == "sql_read_only"
    assert result["provider_contacted"] is True
    assert result["row_count"] == 1
    assert result["rows"] == [{"region": "Lagos", "total": 250}]
    assert result["truncated"] is False


def test_sql_backend_rejects_non_select_statements_before_connecting():
    calls = []
    backend = SQLAnalyticsBackend(lambda: calls.append("connected"))

    with pytest.raises(ValueError, match="Only read-only SELECT"):
        backend.execute("sql_query", sql="DELETE FROM customers")

    assert calls == []


def test_sql_backend_rejects_multiple_statements():
    backend = SQLAnalyticsBackend(lambda: None)

    with pytest.raises(ValueError, match="prohibited"):
        backend.execute(
            "sql_query",
            sql="SELECT * FROM customers; DROP TABLE customers",
        )


def test_sql_backend_enforces_result_row_limit():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE numbers (value INTEGER)")
    connection.executemany(
        "INSERT INTO numbers (value) VALUES (?)",
        [(1,), (2,), (3,)],
    )

    result = SQLAnalyticsBackend(lambda: connection, max_rows=2).execute(
        "sql_query",
        sql="SELECT value FROM numbers ORDER BY value",
    )

    assert result["row_count"] == 2
    assert result["truncated"] is True
    assert result["rows"] == [{"value": 1}, {"value": 2}]


def test_sql_backend_reports_missing_connection_configuration():
    backend = SQLAnalyticsBackend()

    status = backend.availability()

    assert status.available is False
    assert "connection factory" in status.reason
    assert "credentials" in status.missing_requirements


def test_router_can_select_explicit_sql_backend():
    connection = sqlite3.connect(":memory:")
    connection.execute("CREATE TABLE metrics (value INTEGER)")
    connection.execute("INSERT INTO metrics (value) VALUES (42)")

    registry = AnalyticsBackendRegistry()
    registry.register(SQLAnalyticsBackend(lambda: connection))

    result = AnalyticsRouter(registry).execute(
        operation="sql_query",
        backend="sql",
        sql="SELECT value FROM metrics",
    )

    assert result["execution_backend"] == "sql"
    assert result["backend_selection"] == "explicit"
    assert result["rows"] == [{"value": 42}]
