"""Generate a scoped PostgreSQL adapter for standalone client runtimes."""

from __future__ import annotations


def apply_client_runtime_postgres(
    files: dict[str, str], integration_names: list[str]
) -> None:
    """Include PostgreSQL only when the project explicitly requests it."""
    normalized = {
        item.strip().casefold()
        for item in integration_names
        if isinstance(item, str) and item.strip()
    }
    if not normalized.intersection({"postgres", "postgresql"}):
        return

    files["postgres_adapter.py"] = r'''"""Client-owned, allowlisted PostgreSQL adapter."""
import os
import re

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")
MAX_ROWS = 500
MAX_COLUMNS = 50
DATABASE_URL_ENV = "CLIENT_POSTGRES_DATABASE_URL"
ALLOWED_TABLES_ENV = "CLIENT_POSTGRES_ALLOWED_TABLES"


def _allowed_tables():
    raw = os.environ.get(ALLOWED_TABLES_ENV, "")
    return {item.strip() for item in raw.split(",") if item.strip()}


def _identifier(value, label="identifier"):
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid " + label + "; use a simple SQL identifier.")
    return '"' + value.replace('"', '""') + '"'


def _table(value):
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ValueError("Invalid table name.")
    if value not in _allowed_tables():
        raise PermissionError("Requested table is not in the client table allowlist.")
    return _identifier(value, "table name")


def _connection_factory():
    url = os.environ.get(DATABASE_URL_ENV, "").strip()
    if not url:
        raise RuntimeError(DATABASE_URL_ENV + " is not configured.")
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc:
        raise RuntimeError("The client PostgreSQL driver is not installed.") from exc
    return psycopg.connect(url, connect_timeout=10, row_factory=dict_row)


def _bounded_limit(value):
    if isinstance(value, bool):
        raise ValueError("limit must be an integer from 1 to 500.")
    try:
        limit = int(value)
    except (TypeError, ValueError):
        raise ValueError("limit must be an integer from 1 to 500.") from None
    if not 1 <= limit <= MAX_ROWS:
        raise ValueError("limit must be an integer from 1 to 500.")
    return limit


def execute_postgres_database(**kwargs):
    operation = str(kwargs.get("operation", "prepare")).strip().lower()
    supported = {"prepare", "test_connection", "list_tables", "select", "insert", "update"}
    if operation not in supported:
        return {
            "success": False, "status": "unsupported",
            "provider": "postgresql", "provider_contacted": False,
            "error": "Unsupported PostgreSQL operation.",
        }
    if operation == "prepare":
        return {
            "success": True, "status": "prepared",
            "provider": "postgresql", "provider_contacted": False,
        }
    if not os.environ.get(DATABASE_URL_ENV, "").strip():
        return {
            "success": False, "status": "provider_unconfigured",
            "provider": "postgresql", "provider_contacted": False,
            "error": DATABASE_URL_ENV + " is not configured.",
        }
    connection = cursor = None
    contacted = False
    try:
        connection = _connection_factory()
        cursor = connection.cursor()
        contacted = True
        if operation == "test_connection":
            cursor.execute("SELECT 1")
            if not cursor.fetchone():
                raise RuntimeError("PostgreSQL verification returned no result.")
            return {
                "success": True, "status": "verified",
                "operation": operation, "provider": "postgresql",
                "provider_contacted": True,
            }
        if operation == "list_tables":
            tables = sorted(_allowed_tables())
            return {
                "success": True, "status": "listed",
                "operation": operation, "provider": "postgresql",
                "provider_contacted": True, "tables": tables,
                "table_scope_configured": bool(tables),
            }
        table = _table(kwargs.get("table"))
        if operation == "select":
            columns = kwargs.get("columns", ["*"])
            if not isinstance(columns, list) or not columns or len(columns) > MAX_COLUMNS:
                raise ValueError("columns must be a non-empty list of at most 50 names.")
            selected = "*" if columns == ["*"] else ", ".join(
                _identifier(column, "column name") for column in columns
            )
            filters = kwargs.get("filters", {})
            if not isinstance(filters, dict) or len(filters) > 20:
                raise ValueError("filters must be an object with at most 20 fields.")
            where_parts, values = [], []
            for key, value in filters.items():
                where_parts.append(_identifier(key, "filter column") + " = %s")
                values.append(value)
            where = (" WHERE " + " AND ".join(where_parts)) if where_parts else ""
            limit = _bounded_limit(kwargs.get("limit", 100))
            cursor.execute(
                "SELECT " + selected + " FROM " + table + where + " LIMIT %s",
                tuple(values + [limit]),
            )
            rows = cursor.fetchall()
            return {
                "success": True, "status": "selected", "operation": operation,
                "provider": "postgresql", "provider_contacted": True,
                "rows": [dict(row) if isinstance(row, dict) else row for row in rows],
                "row_count": len(rows), "limit": limit,
            }
        values = kwargs.get("values")
        if not isinstance(values, dict) or not values or len(values) > MAX_COLUMNS:
            raise ValueError("values must be a non-empty object with at most 50 fields.")
        columns = list(values)
        quoted = [_identifier(column, "column name") for column in columns]
        if operation == "insert":
            placeholders = ", ".join(["%s"] * len(columns))
            sql = (
                "INSERT INTO " + table + " (" + ", ".join(quoted) +
                ") VALUES (" + placeholders + ") RETURNING *"
            )
            cursor.execute(sql, tuple(values[column] for column in columns))
        else:
            record_id = kwargs.get("record_id")
            id_column = kwargs.get("id_column", "id")
            if record_id is None or isinstance(record_id, (dict, list, bool)):
                raise ValueError("record_id must be a scalar value for update.")
            if id_column in values:
                raise ValueError("The identifier column cannot also be updated.")
            assignments = ", ".join(column + " = %s" for column in quoted)
            sql = (
                "UPDATE " + table + " SET " + assignments + " WHERE " +
                _identifier(id_column, "identifier column") + " = %s RETURNING *"
            )
            cursor.execute(
                sql, tuple(values[column] for column in columns) + (record_id,)
            )
        rows = cursor.fetchall()
        if not rows:
            connection.rollback()
            return {
                "success": False, "status": "not_found",
                "operation": operation, "provider": "postgresql",
                "provider_contacted": True,
                "error": "No matching database record was returned.",
            }
        connection.commit()
        return {
            "success": True,
            "status": "created" if operation == "insert" else "updated",
            "operation": operation, "provider": "postgresql",
            "provider_contacted": True,
            "rows": [dict(row) if isinstance(row, dict) else row for row in rows],
            "row_count": len(rows),
        }
    except PermissionError as exc:
        if connection is not None:
            connection.rollback()
        return {
            "success": False, "status": "scope_denied",
            "provider": "postgresql", "provider_contacted": contacted,
            "error": str(exc),
        }
    except (ValueError, TypeError) as exc:
        if connection is not None:
            connection.rollback()
        return {
            "success": False, "status": "invalid_input",
            "provider": "postgresql", "provider_contacted": contacted,
            "error": str(exc),
        }
    except Exception:
        if connection is not None:
            try:
                connection.rollback()
            except Exception:
                pass
        return {
            "success": False, "status": "connection_or_query_failed",
            "provider": "postgresql", "provider_contacted": contacted,
            "error": "Database operation failed; provider details were not exposed.",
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
'''

    env = files[".env.example"]
    additions = (
        "CLIENT_POSTGRES_DATABASE_URL=postgresql://client_user:replace-me@db.example.com:5432/client_db?sslmode=require\n"
        "CLIENT_POSTGRES_ALLOWED_TABLES=customers,orders\n"
    )
    if "CLIENT_POSTGRES_DATABASE_URL=" not in env:
        files[".env.example"] = env + additions

    requirements = files.get("requirements.txt", "")
    if "psycopg[binary]" not in requirements:
        files["requirements.txt"] = requirements + "psycopg[binary]>=3.2,<4\n"

    dockerfile = files["Dockerfile"]
    if "pip install --no-cache-dir -r requirements.txt" not in dockerfile:
        dockerfile = dockerfile.replace(
            "COPY . .\n",
            "COPY . .\nRUN pip install --no-cache-dir -r requirements.txt\n",
            1,
        )
    files["Dockerfile"] = dockerfile

    readme = files["README.md"]
    section = """

## PostgreSQL database integration

This adapter is included only when PostgreSQL or Postgres is explicitly listed
in the project integrations. Configure CLIENT_POSTGRES_DATABASE_URL and
CLIENT_POSTGRES_ALLOWED_TABLES in the client-owned .env file. Use a dedicated
database/user with the minimum required privileges; require TLS for remote
connections and keep the URL out of workflow payloads, source files and results.

The allowlisted postgres_database task supports prepare, read-only
test_connection, list_tables, bounded select, parameterized insert and update.
Only simple identifiers and tables named in CLIENT_POSTGRES_ALLOWED_TABLES are
accepted. Reads are limited to 500 rows and 50 columns; filters and values use
parameterized SQL. Arbitrary SQL, schema changes and deletes are not supported.
Write operations require the workflow's explicit human-approval controls.
The generated Docker image installs the optional psycopg driver. Connection and
query failures are sanitized; credentials and connection strings are never
returned. Test with a dedicated non-production database before client handover.
"""
    if "## PostgreSQL database integration" not in readme:
        files["README.md"] = readme + section
