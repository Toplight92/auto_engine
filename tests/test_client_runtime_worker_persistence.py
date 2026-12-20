import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package
from app.core.client_task_contract import compile_client_task_contract


class ClientRuntimeWorkerPersistenceTests(unittest.TestCase):
    def test_generated_worker_executes_workflow_and_result_survives_worker_restart(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            root.mkdir()
            database = Path(temporary) / "client.sqlite3"
            contract = compile_client_task_contract(
                project_id="worker-persistence-client",
                project_code="AE-2026-000796",
                workflow={
                    "steps": [
                        {
                            "step_id": "count-records",
                            "runtime_task": "count_records",
                            "depends_on": [],
                        }
                    ]
                },
                approved=True,
            )
            manifest = build_client_runtime_manifest(
                project_id="worker-persistence-client",
                project_code="AE-2026-000796",
                client_name="Worker Persistence Client",
                required_capabilities=["workflow_engine"],
            )
            package = build_client_runtime_package(manifest, task_contract=contract)
            for filename, source in package["files"].items():
                (root / filename).write_text(source, encoding="utf-8")

            contract_file = root / "task-contract.json"
            contract_data = json.loads(contract_file.read_text(encoding="utf-8"))
            contract_data["execution_enabled"] = True
            contract_file.write_text(
                json.dumps(contract_data, sort_keys=True), encoding="utf-8"
            )

            previous_database = os.environ.get("CLIENT_DATABASE_PATH")
            os.environ["CLIENT_DATABASE_PATH"] = str(database)
            module_names = ("tasks", "workflow_runner", "authorization", "worker")
            previous_modules = {name: sys.modules.pop(name, None) for name in module_names}
            sys.path.insert(0, str(root))
            try:
                def load_worker():
                    spec = importlib.util.spec_from_file_location(
                        "worker", root / "worker.py"
                    )
                    module = importlib.util.module_from_spec(spec)
                    sys.modules["worker"] = module
                    spec.loader.exec_module(module)
                    return module

                worker = load_worker()
                worker.execution_authorized = lambda *args: True
                worker.initialize()

                payload = {
                    "step_payloads": {
                        "count-records": {"records": ["a", "b", "c", "d"]}
                    },
                    "approvals": {},
                }
                with sqlite3.connect(database) as connection:
                    cursor = connection.execute(
                        "INSERT INTO jobs(task,payload,status) VALUES (?,?,?)",
                        ("__workflow__", json.dumps(payload), "queued"),
                    )
                    job_id = cursor.lastrowid

                self.assertTrue(worker.run_once())
                with sqlite3.connect(database) as connection:
                    completed = connection.execute(
                        "SELECT status,result_json,error_message,attempt_count "
                        "FROM jobs WHERE id=?",
                        (job_id,),
                    ).fetchone()
                self.assertEqual(completed[0], "completed")
                self.assertIsNone(completed[2])
                self.assertEqual(completed[3], 1)
                result = json.loads(completed[1])
                self.assertEqual(result["workflow_status"], "completed")
                self.assertEqual(
                    result["step_results"]["count-records"], {"count": 4}
                )

                # Simulate a fresh worker process loading the same client-owned DB.
                for name in module_names:
                    sys.modules.pop(name, None)
                restarted_worker = load_worker()
                restarted_worker.execution_authorized = lambda *args: True
                restarted_worker.initialize()
                with sqlite3.connect(database) as connection:
                    persisted = connection.execute(
                        "SELECT status,result_json,error_message,attempt_count "
                        "FROM jobs WHERE id=?",
                        (job_id,),
                    ).fetchone()
                self.assertEqual(persisted, completed)
                self.assertFalse(restarted_worker.run_once())
            finally:
                sys.path.remove(str(root))
                for name in module_names:
                    sys.modules.pop(name, None)
                    if previous_modules[name] is not None:
                        sys.modules[name] = previous_modules[name]
                if previous_database is None:
                    os.environ.pop("CLIENT_DATABASE_PATH", None)
                else:
                    os.environ["CLIENT_DATABASE_PATH"] = previous_database


if __name__ == "__main__":
    unittest.main()
