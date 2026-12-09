"""Approval-gated PostgreSQL database adapter with strict table scoping.

The adapter never accepts caller-supplied SQL. Identifiers are validated and
quoted, values are passed as DB-API parameters, and every connection is closed.
"""
from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict, List, Optional

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
_MAX_ROWS = 500
_MAX_COLUMNS = 50


def database_configured() -> bool:
    return bool(os.getenv("AUTO_ENGINE_DATABASE_URL", "").strip())


def allowed_tables() -> set[str]:
    raw = os.getenv("AUTO_ENGINE_DATABASE_ALLOWED_TABLES", "")
    return {item.strip() for item in raw.split(",") if item.strip()}


def _identifier(value: Any, label: str = "identifier") -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError(f"Invalid {label}; use a simple SQL identifier.")
    return '"' + value.replace('"', '""') + '"'


def _table(value: Any) -> str:
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid table name.")
    if value not in allowed_tables():
        raise PermissionError("The requested table is not in AUTO_ENGINE_DATABASE_ALLOWED_TABLES.")
    return _identifier(value, "table name")


def _connection_factory() -> Any:
    url = os.getenv("AUTO_ENGINE_DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError("PostgreSQL connection is not configured.")
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError("Install the optional psycopg database driver.") from exc
    return psycopg.connect(url, connect_timeout=10, row_factory=dict_row)


def _bounded_limit(value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError("limit must be an integer from 1 to 500.")
    try:
        limit = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("limit must be an integer from 1 to 500.") from exc
    if not 1 <= limit <= _MAX_ROWS:
        raise ValueError("limit must be an integer from 1 to 500.")
    return limit


def execute_postgres_database(
    *,
    operation: str = "prepare",
    connection_factory: Optional[Callable[[], Any]] = None,
    **kwargs: Any,
) -> Dict[str, Any]:
    operation = str(operation).strip().lower()
    supported = {"prepare", "test_connection", "list_tables", "select", "insert", "update"}
    if operation not in supported:
        return {"success": False, "status": "unsupported", "provider": "postgresql",
                "provider_contacted": False, "error": "Unsupported database operation."}
    if operation == "prepare":
        return {"success": True, "status": "prepared", "provider": "postgresql",
                "provider_contacted": False,
                "message": "Database operation prepared locally; no provider was contacted."}
    factory = connection_factory or _connection_factory
    if connection_factory is None and not database_configured():
        return {"success": False, "status": "provider_unconfigured", "provider": "postgresql",
                "provider_contacted": False, "error": "AUTO_ENGINE_DATABASE_URL is not configured."}
    connection = cursor = None
    contacted = False
    try:
        connection = factory()
        cursor = connection.cursor()
        contacted = True
        if operation == "test_connection":
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
            if not row:
                raise RuntimeError("Database verification returned no result.")
            return {"success": True, "status": "verified", "operation": operation,
                    "provider": "postgresql", "provider_contacted": True,
                    "message": "PostgreSQL connection verified."}
        if operation == "list_tables":
            tables = sorted(allowed_tables())
            return {"success": True, "status": "listed", "operation": operation,
                    "provider": "postgresql", "provider_contacted": True,
                    "tables": tables, "table_scope_configured": bool(tables)}
        table = _table(kwargs.get("table"))
        if operation == "select":
            columns = kwargs.get("columns", ["*"])
            if not isinstance(columns, list) or not columns or len(columns) > _MAX_COLUMNS:
                raise ValueError("columns must be a non-empty list of at most 50 names.")
            selected = "*" if columns == ["*"] else ", ".join(_identifier(c, "column name") for c in columns)
            filters = kwargs.get("filters", {})
            if not isinstance(filters, dict) or len(filters) > 20:
                raise ValueError("filters must be an object with at most 20 fields.")
            where_parts, values = [], []
            for key, value in filters.items():
                where_parts.append(_identifier(key, "filter column") + " = %s")
                values.append(value)
            where = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""
            limit = _bounded_limit(kwargs.get("limit", 100))
            cursor.execute("SELECT " + selected + " FROM " + table + where + " LIMIT %s", tuple(values + [limit]))
            rows = cursor.fetchall()
            return {"success": True, "status": "selected", "operation": operation,
                    "provider": "postgresql", "provider_contacted": True,
                    "rows": [dict(row) if isinstance(row, dict) else row for row in rows],
                    "row_count": len(rows), "limit": limit}
        values = kwargs.get("values")
        if not isinstance(values, dict) or not values or len(values) > _MAX_COLUMNS:
            raise ValueError("values must be a non-empty object with at most 50 fields.")
        columns = list(values)
        quoted = [_identifier(c, "column name") for c in columns]
        if operation == "insert":
            placeholders = ", ".join(["%s"] * len(columns))
            sql = "INSERT INTO " + table + " (" + ", ".join(quoted) + ") VALUES (" + placeholders + ") RETURNING *"
            cursor.execute(sql, tuple(values[c] for c in columns))
        else:
            record_id = kwargs.get("record_id")
            id_column = kwargs.get("id_column", "id")
            if record_id is None:
                raise ValueError("record_id is required for update.")
            if id_column in values:
                raise ValueError("The identifier column cannot also be updated.")
            assignments = ", ".join(column + " = %s" for column in quoted)
            sql = "UPDATE " + table + " SET " + assignments + " WHERE " + _identifier(id_column, "identifier column") + " = %s RETURNING *"
            cursor.execute(sql, tuple(values[c] for c in columns) + (record_id,))
        rows = cursor.fetchall()
        if not rows:
            connection.rollback()
            return {"success": False, "status": "not_found", "operation": operation,
                    "provider": "postgresql", "provider_contacted": True,
                    "error": "No matching database record was returned."}
        connection.commit()
        return {"success": True, "status": "created" if operation == "insert" else "updated",
                "operation": operation, "provider": "postgresql",
                "provider_contacted": True,
                "rows": [dict(row) if isinstance(row, dict) else row for row in rows],
                "row_count": len(rows)}
    except PermissionError as exc:
        if connection is not None:
            connection.rollback()
        return {"success": False, "status": "scope_denied", "provider": "postgresql",
                "provider_contacted": contacted, "error": str(exc)}
    except (ValueError, TypeError) as exc:
        if connection is not None:
            connection.rollback()
        return {"success": False, "status": "invalid_input", "provider": "postgresql",
                "provider_contacted": contacted, "error": str(exc)}
    except Exception:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                pass
        return {"success": False, "status": "connection_or_query_failed",
                "provider": "postgresql", "provider_contacted": contacted,
                "error": "Database operation failed; provider details were not exposed."}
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
