"""Read-only SQL analytics adapter for DB-API compatible drivers."""

from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional

from app.core.analytics.backends import BackendAvailability


_FORBIDDEN_SQL_KEYWORDS = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|TRUNCATE|REPLACE|"
    r"GRANT|REVOKE|ATTACH|DETACH|PRAGMA|VACUUM|CALL|EXEC|EXECUTE)\b",
    re.IGNORECASE,
)


class SQLAnalyticsBackend:
    """Execute bounded, parameterized SELECT queries through a DB-API factory.

    The factory must return a fresh connection configured with read-only
    credentials. The adapter closes each connection after the query.
    """

    name = "sql"
    supported_operations = frozenset({"sql_query"})

    def __init__(
        self,
        connection_factory: Optional[Callable[[], Any]] = None,
        *,
        max_rows: int = 1000,
    ) -> None:
        if not isinstance(max_rows, int) or isinstance(max_rows, bool) or max_rows < 1:
            raise ValueError("max_rows must be a positive integer.")
        self.connection_factory = connection_factory
        self.max_rows = max_rows

    def availability(self) -> BackendAvailability:
        if not callable(self.connection_factory):
            return BackendAvailability(
                available=False,
                reason="No SQL connection factory is configured.",
                missing_requirements=("database driver", "connection factory", "credentials"),
            )
        return BackendAvailability(available=True)

    def execute(self, operation: str, **kwargs: Any) -> Dict[str, Any]:
        if operation != "sql_query":
            raise ValueError(f"Unsupported SQL analytics operation: {operation}")

        sql = kwargs.get("sql")
        if not isinstance(sql, str) or not sql.strip():
            raise ValueError("A SQL query is required.")

        statement = sql.strip()
        if statement.endswith(";"):
            statement = statement[:-1].rstrip()

        if not re.match(r"^SELECT\b", statement, re.IGNORECASE):
            raise ValueError("Only read-only SELECT queries are permitted.")
        if ";" in statement or _FORBIDDEN_SQL_KEYWORDS.search(statement):
            raise ValueError(
                "The SQL query contains a prohibited statement or keyword."
            )

        parameters = kwargs.get("parameters", ())
        if not isinstance(parameters, (tuple, list, dict)):
            raise TypeError("SQL parameters must be a tuple, list, or dictionary.")

        connection = None
        cursor = None
        try:
            connection = self.connection_factory()
            cursor = connection.cursor()
            cursor.execute(statement, parameters)

            if cursor.description is None:
                raise ValueError("The SQL query did not return a result set.")

            columns = [str(column[0]) for column in cursor.description]
            fetched = cursor.fetchmany(self.max_rows + 1)
            truncated = len(fetched) > self.max_rows
            rows = fetched[: self.max_rows]

            return {
                "success": True,
                "operation": operation,
                "columns": columns,
                "rows": [dict(zip(columns, row)) for row in rows],
                "row_count": len(rows),
                "truncated": truncated,
                "execution_mode": "sql_read_only",
                "provider_contacted": True,
            }
        finally:
            if cursor is not None:
                try:
                    cursor.close()
                except Exception:
                    pass
            if connection is not None:
                try:
                    connection.close()
                except Exception:
                    pass
