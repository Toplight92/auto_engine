import importlib.util
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_task_contract import RUNTIME_TASK_SCHEMAS
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimePostgresAdapterTests(unittest.TestCase):
    def _manifest(self, integrations):
        return build_client_runtime_manifest(
            project_id="postgres-client",
            client_name="Postgres Client",
            project_code="AE-2026-000791",
            required_capabilities=["workflow_engine"],
            integrations=integrations,
            workflow_trigger="manual",
        )

    def _contract(self, manifest):
        return {
            "schema_version": "1.0",
            "project_id": manifest["project_id"],
            "project_code": manifest["project_code"],
            "workflow_approved": True,
            "contract_status": "ready",
            "task_definitions": [{
                "step_id": "database_step",
                "name": "Read customer records",
                "task_name": "postgres_database",
                "payload_schema": RUNTIME_TASK_SCHEMAS["postgres_database"],
                "depends_on": [],
                "requires_human_approval": True,
                "on_error": "Stop and notify the custodian.",
            }],
            "unmapped_workflow_steps": [],
            "execution_enabled": False,
        }

    def _load_adapter(self, root, package):
        path = root / "postgres_adapter.py"
        path.write_text(package["files"]["postgres_adapter.py"], encoding="utf-8")
        spec = importlib.util.spec_from_file_location("generated_postgres_adapter", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_adapter_is_included_only_for_explicit_postgres_integration(self):
        manifest = self._manifest([{"system": "PostgreSQL"}])
        package = build_client_runtime_package(
            manifest, task_contract=self._contract(manifest)
        )
        self.assertIn("postgres_adapter.py", package["files"])
        self.assertIn("postgres_database", package["files"]["tasks.py"])
        self.assertIn("CLIENT_POSTGRES_DATABASE_URL", package["files"][".env.example"])
        self.assertIn("psycopg[binary]>=3.2,<4", package["files"]["requirements.txt"])
        self.assertIn("pip install --no-cache-dir -r requirements.txt", package["files"]["Dockerfile"])
        self.assertNotIn("AUTO_ENGINE_DATABASE_URL", "".join(package["files"].values()))
        for filename, source in package["files"].items():
            if filename.endswith(".py"):
                compile(source, filename, "exec")

    def test_postgres_task_requires_explicit_manifest_integration(self):
        manifest = self._manifest([])
        with self.assertRaisesRegex(ValueError, "explicit PostgreSQL integration"):
            build_client_runtime_package(
                manifest, task_contract=self._contract(manifest)
            )
        package = build_client_runtime_package(manifest)
        self.assertNotIn("postgres_adapter.py", package["files"])
        self.assertEqual(package["files"]["requirements.txt"], "")

    def test_prepare_is_local_and_task_dispatch_works(self):
        manifest = self._manifest([{"system": "PostgreSQL"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            module = self._load_adapter(root, package)
            result = module.execute_postgres_database(operation="prepare")
            self.assertTrue(result["success"])
            self.assertFalse(result["provider_contacted"])
            (root / "tasks.py").write_text(package["files"]["tasks.py"], encoding="utf-8")
            sys.path.insert(0, str(root))
            try:
                spec = importlib.util.spec_from_file_location(
                    "generated_postgres_tasks", root / "tasks.py"
                )
                tasks = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(tasks)
                dispatched = tasks.handle("postgres_database", {"operation": "prepare"})
                self.assertTrue(dispatched["success"])
            finally:
                sys.path.remove(str(root))

    def test_select_uses_parameterized_values_and_enforces_table_allowlist(self):
        manifest = self._manifest([{"system": "PostgreSQL"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            module = self._load_adapter(Path(temporary), package)
            cursor = MagicMock()
            cursor.fetchall.return_value = [{"id": 7, "name": "Ada"}]
            connection = MagicMock()
            connection.cursor.return_value = cursor
            previous_url = os.environ.get("CLIENT_POSTGRES_DATABASE_URL")
            previous_tables = os.environ.get("CLIENT_POSTGRES_ALLOWED_TABLES")
            os.environ["CLIENT_POSTGRES_DATABASE_URL"] = "postgresql://client:secret@db.example.test/client"
            os.environ["CLIENT_POSTGRES_ALLOWED_TABLES"] = "customers"
            try:
                with patch.object(module, "_connection_factory", return_value=connection):
                    result = module.execute_postgres_database(
                        operation="select", table="customers",
                        columns=["id", "name"], filters={"status": "active"}, limit=10,
                    )
                    denied = module.execute_postgres_database(
                        operation="select", table="orders", columns=["id"],
                    )
                self.assertTrue(result["success"])
                self.assertEqual(result["rows"], [{"id": 7, "name": "Ada"}])
                sql, values = cursor.execute.call_args.args
                self.assertIn('SELECT "id", "name" FROM "customers"', sql)
                self.assertIn('"status" = %s', sql)
                self.assertEqual(values, ("active", 10))
                self.assertEqual(denied["status"], "scope_denied")
            finally:
                if previous_url is None:
                    os.environ.pop("CLIENT_POSTGRES_DATABASE_URL", None)
                else:
                    os.environ["CLIENT_POSTGRES_DATABASE_URL"] = previous_url
                if previous_tables is None:
                    os.environ.pop("CLIENT_POSTGRES_ALLOWED_TABLES", None)
                else:
                    os.environ["CLIENT_POSTGRES_ALLOWED_TABLES"] = previous_tables

    def test_insert_and_update_commit_and_invalid_update_rolls_back(self):
        manifest = self._manifest([{"system": "PostgreSQL"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            module = self._load_adapter(Path(temporary), package)
            cursor = MagicMock()
            cursor.fetchall.return_value = [{"id": 9, "name": "Ada"}]
            connection = MagicMock()
            connection.cursor.return_value = cursor
            previous_url = os.environ.get("CLIENT_POSTGRES_DATABASE_URL")
            previous_tables = os.environ.get("CLIENT_POSTGRES_ALLOWED_TABLES")
            os.environ["CLIENT_POSTGRES_DATABASE_URL"] = "postgresql://client:secret@db.example.test/client"
            os.environ["CLIENT_POSTGRES_ALLOWED_TABLES"] = "customers"
            try:
                with patch.object(module, "_connection_factory", return_value=connection):
                    created = module.execute_postgres_database(
                        operation="insert", table="customers", values={"name": "Ada"}
                    )
                    updated = module.execute_postgres_database(
                        operation="update", table="customers",
                        values={"name": "Ada Lovelace"}, record_id=9,
                    )
                    invalid = module.execute_postgres_database(
                        operation="update", table="customers", values={"name": "Ada"}
                    )
                self.assertTrue(created["success"])
                self.assertTrue(updated["success"])
                self.assertEqual(connection.commit.call_count, 2)
                self.assertEqual(invalid["status"], "invalid_input")
                self.assertGreaterEqual(connection.rollback.call_count, 1)
            finally:
                if previous_url is None:
                    os.environ.pop("CLIENT_POSTGRES_DATABASE_URL", None)
                else:
                    os.environ["CLIENT_POSTGRES_DATABASE_URL"] = previous_url
                if previous_tables is None:
                    os.environ.pop("CLIENT_POSTGRES_ALLOWED_TABLES", None)
                else:
                    os.environ["CLIENT_POSTGRES_ALLOWED_TABLES"] = previous_tables

    def test_limits_and_unsafe_identifiers_are_rejected(self):
        manifest = self._manifest([{"system": "PostgreSQL"}])
        package = build_client_runtime_package(manifest)
        with tempfile.TemporaryDirectory() as temporary:
            module = self._load_adapter(Path(temporary), package)
            previous_url = os.environ.get("CLIENT_POSTGRES_DATABASE_URL")
            previous_tables = os.environ.get("CLIENT_POSTGRES_ALLOWED_TABLES")
            os.environ["CLIENT_POSTGRES_DATABASE_URL"] = "postgresql://client:secret@db.example.test/client"
            os.environ["CLIENT_POSTGRES_ALLOWED_TABLES"] = "customers"
            try:
                with patch.object(module, "_connection_factory") as factory:
                    invalid_limit = module.execute_postgres_database(
                        operation="select", table="customers", limit=True
                    )
                    invalid_table = module.execute_postgres_database(
                        operation="select", table="customers;DROP TABLE customers"
                    )
                self.assertEqual(invalid_limit["status"], "invalid_input")
                self.assertEqual(invalid_table["status"], "invalid_input")
                self.assertEqual(factory.call_count, 2)
                factory.return_value.cursor.return_value.execute.assert_not_called()
            finally:
                if previous_url is None:
                    os.environ.pop("CLIENT_POSTGRES_DATABASE_URL", None)
                else:
                    os.environ["CLIENT_POSTGRES_DATABASE_URL"] = previous_url
                if previous_tables is None:
                    os.environ.pop("CLIENT_POSTGRES_ALLOWED_TABLES", None)
                else:
                    os.environ["CLIENT_POSTGRES_ALLOWED_TABLES"] = previous_tables


if __name__ == "__main__":
    unittest.main()
