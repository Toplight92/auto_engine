import importlib.util
import os
import sqlite3
import sys
import tempfile
import time
import unittest
from pathlib import Path

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeFailureRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        manifest = build_client_runtime_manifest(
            project_id="failure-recovery-project",
            project_code="AE-2026-000422",
            client_name="Failure Recovery Test",
            required_capabilities=["workflow_engine"],
        )
        package = build_client_runtime_package(manifest)
        for name, content in package["files"].items():
            (self.root / name).write_text(content, encoding="utf-8")
        self.previous = {
            key: os.environ.get(key)
            for key in ("CLIENT_DATABASE_PATH", "CLIENT_MAX_JOB_ATTEMPTS", "CLIENT_STALE_JOB_SECONDS")
        }
        os.environ["CLIENT_DATABASE_PATH"] = str(self.root / "client.sqlite3")
        os.environ["CLIENT_MAX_JOB_ATTEMPTS"] = "3"
        os.environ["CLIENT_STALE_JOB_SECONDS"] = "900"
        self.old_path = list(sys.path)
        self.old_bytecode = sys.dont_write_bytecode
        sys.path.insert(0, str(self.root))
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("generated_resilience_worker", self.root / "worker.py")
        self.worker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.worker)
        self.worker.initialize()

    def tearDown(self):
        sys.path[:] = self.old_path
        sys.dont_write_bytecode = self.old_bytecode
        for key, value in self.previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temp.cleanup()

    def test_stale_running_job_is_requeued_and_completes_after_worker_restart(self):
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            db.execute(
                "INSERT INTO jobs(task,payload,status,attempt_count,created_at,started_at) VALUES (?,?,?,?,?,?)",
                ("count_records", '{"records":[1,2,3]}', "running", 1, time.time()-1000, time.time()-1000),
            )
        self.worker.initialize()
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            row = db.execute("SELECT status,attempt_count,error_message FROM jobs WHERE id=1").fetchone()
        self.assertEqual(row[0], "queued")
        self.assertEqual(row[1], 1)
        self.assertIn("recovered after worker interruption", row[2])

        self.assertTrue(self.worker.run_once())
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            row = db.execute("SELECT status,attempt_count,result_json,error_message,started_at FROM jobs WHERE id=1").fetchone()
        self.assertEqual(row[0], "completed")
        self.assertEqual(row[1], 2)
        self.assertEqual(row[2], '{"count":3}')
        self.assertIsNone(row[3])
        self.assertIsNone(row[4])

    def test_stale_job_at_retry_limit_is_failed_not_retried(self):
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            db.execute(
                "INSERT INTO jobs(task,payload,status,attempt_count,created_at,started_at) VALUES (?,?,?,?,?,?)",
                ("count_records", '{"records":[1]}', "running", 3, time.time()-1000, time.time()-1000),
            )
        self.worker.initialize()
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            row = db.execute("SELECT status,attempt_count,error_message,started_at FROM jobs WHERE id=1").fetchone()
        self.assertEqual(row[0], "failed")
        self.assertEqual(row[1], 3)
        self.assertEqual(row[2], "worker_lease_expired: retry limit reached")
        self.assertIsNone(row[3])
        self.assertFalse(self.worker.run_once())

    def test_recent_running_job_is_not_reset_on_worker_restart(self):
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            db.execute(
                "INSERT INTO jobs(task,payload,status,attempt_count,created_at,started_at) VALUES (?,?,?,?,?,?)",
                ("count_records", '{"records":[1]}', "running", 1, time.time(), time.time()),
            )
        self.worker.initialize()
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            row = db.execute("SELECT status,attempt_count FROM jobs WHERE id=1").fetchone()
        self.assertEqual(row, ("running", 1))

    def test_generated_worker_compiles_and_has_bounded_database_retry(self):
        source = (self.root / "worker.py").read_text(encoding="utf-8")
        compile(source, "worker.py", "exec")
        self.assertIn("min(delay*2,30)", source)
        self.assertIn("CLIENT_MAX_JOB_ATTEMPTS", source)
        self.assertIn("recover_interrupted_jobs(d)", source)


if __name__ == "__main__":
    unittest.main()
