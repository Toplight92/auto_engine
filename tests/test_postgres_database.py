"""Tests for the scoped PostgreSQL database adapter."""
import os
import unittest
from unittest.mock import patch

from app.tools.implementations.postgres_database import execute_postgres_database


class FakeCursor:
    def __init__(self):
        self.calls = []
        self.description = [("id",)]
    def execute(self, sql, params=()):
        self.calls.append((sql, params))
    def fetchone(self):
        return (1,)
    def fetchall(self):
        return [{"id": 7}]
    def close(self):
        pass


class FakeConnection:
    def __init__(self):
        self.fake_cursor = FakeCursor()
        self.committed = False
        self.rolled_back = False
        self.closed = False
    def cursor(self):
        return self.fake_cursor
    def commit(self):
        self.committed = True
    def rollback(self):
        self.rolled_back = True
    def close(self):
        self.closed = True


class PostgresDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.connection = FakeConnection()
        self.factory = lambda: self.connection
        self.env = patch.dict(os.environ, {
            "AUTO_ENGINE_DATABASE_URL": "postgresql://user:pass@example.test/db",
            "AUTO_ENGINE_DATABASE_ALLOWED_TABLES": "customers,orders",
        })
        self.env.start()
        self.addCleanup(self.env.stop)

    def run_db(self, **kwargs):
        return execute_postgres_database(connection_factory=self.factory, **kwargs)

    def test_connection_verification(self):
        result = self.run_db(operation="test_connection")
        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "verified")
        self.assertTrue(self.connection.closed)

    def test_select_uses_bound_values_and_table_allowlist(self):
        result = self.run_db(operation="select", table="customers",
                             columns=["id", "email"], filters={"id": "7"}, limit=10)
        self.assertTrue(result["success"])
        sql, params = self.connection.fake_cursor.calls[0]
        self.assertIn('FROM "customers"', sql)
        self.assertEqual(params, ("7", 10))

    def test_table_outside_allowlist_is_denied(self):
        result = self.run_db(operation="select", table="secrets")
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "scope_denied")

    def test_invalid_identifier_and_raw_sql_are_rejected(self):
        bad = self.run_db(operation="select", table='customers; DROP TABLE customers')
        self.assertFalse(bad["success"])
        self.assertEqual(bad["status"], "invalid_input")
        unsupported = self.run_db(operation="execute_sql", sql="DROP TABLE customers")
        self.assertEqual(unsupported["status"], "unsupported")

    def test_insert_and_update_commit_parameterized_values(self):
        inserted = self.run_db(operation="insert", table="customers",
                                values={"email": "a@example.com"})
        self.assertTrue(inserted["success"])
        self.assertTrue(self.connection.committed)
        self.connection.committed = False
        updated = self.run_db(operation="update", table="customers",
                               record_id=7, values={"email": "b@example.com"})
        self.assertTrue(updated["success"])
        self.assertTrue(self.connection.committed)
        sql, params = self.connection.fake_cursor.calls[-1]
        self.assertIn('WHERE "id" = %s', sql)
        self.assertEqual(params, ("b@example.com", 7))

    def test_missing_runtime_url_never_contacts_provider(self):
        with patch.dict(os.environ, {"AUTO_ENGINE_DATABASE_URL": ""}):
            result = execute_postgres_database(operation="select", table="customers")
        self.assertEqual(result["status"], "provider_unconfigured")
        self.assertFalse(result["provider_contacted"])

    def test_values_are_not_interpolated_into_sql(self):
        payload = "x'; DROP TABLE customers; --"
        self.run_db(operation="insert", table="customers", values={"name": payload})
        sql, params = self.connection.fake_cursor.calls[-1]
        self.assertNotIn(payload, sql)
        self.assertEqual(params, (payload,))


class PostgresReadinessTests(unittest.TestCase):
    def test_database_requires_approval_and_verified_connection_for_readiness(self):
        from app.tools.catalog import register_foundational_tools
        from app.tools.executor import ToolApproval, ToolExecutor
        from app.tools.implementations.foundational import register_foundational_implementations
        from app.tools.registry import ToolRegistry

        registry = ToolRegistry()
        register_foundational_tools(registry)
        executor = ToolExecutor(registry=registry)
        with patch.dict(os.environ, {
            "AUTO_ENGINE_DATABASE_URL": "postgresql://user:pass@example.test/db",
            "AUTO_ENGINE_DATABASE_ALLOWED_TABLES": "customers",
        }):
            register_foundational_implementations(executor)
            tool = registry.get("database")
            self.assertEqual(tool.metadata["production_ready"], "false")
            with patch("app.tools.implementations.postgres_database._connection_factory",
                       side_effect=lambda: FakeConnection()):
                denied = executor.execute("database", operation="test_connection")
            self.assertFalse(denied.success)
            self.assertTrue(denied.requires_approval)
            self.assertEqual(tool.metadata["production_ready"], "false")

            approval = ToolApproval(
                tool_name="database", status="approved",
                approved_by="integration-admin",
                reason="Verify configured PostgreSQL provider",
            )
            with patch("app.tools.implementations.postgres_database._connection_factory",
                       side_effect=lambda: FakeConnection()):
                verified = executor.execute(
                    "database", approval=approval, operation="test_connection",
                )
            self.assertTrue(verified.success)
            self.assertEqual(verified.output["status"], "verified")
            self.assertEqual(tool.metadata["execution_status"], "provider_verified")
            self.assertEqual(tool.metadata["production_ready"], "true")


if __name__ == "__main__":
    unittest.main()
