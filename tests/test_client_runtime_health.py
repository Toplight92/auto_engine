import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeHealthMonitoringTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        manifest = build_client_runtime_manifest(
            project_id="health-monitor-project",
            project_code="AE-2026-000321",
            client_name="Health Monitor Test",
            required_capabilities=["workflow_engine"],
        )
        self.package = build_client_runtime_package(manifest)
        for name, content in self.package["files"].items():
            (self.root / name).write_text(content, encoding="utf-8")
        self.previous = {
            key: os.environ.get(key)
            for key in ("CLIENT_API_TOKEN", "CLIENT_DATABASE_PATH", "CLIENT_WORKER_ID")
        }
        os.environ["CLIENT_API_TOKEN"] = "health-monitor-test-token-123456789"
        os.environ["CLIENT_DATABASE_PATH"] = str(self.root / "client.sqlite3")
        os.environ["CLIENT_WORKER_ID"] = "health-monitor-test-worker"
        self.old_path = list(sys.path)
        sys.path.insert(0, str(self.root))
        self.old_bytecode = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("generated_health_api", self.root / "app.py")
        self.api = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.api)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.api.API)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.thread.join(timeout=3)
        self.server.server_close()
        sys.path[:] = self.old_path
        sys.dont_write_bytecode = self.old_bytecode
        for key, value in self.previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self.temp.cleanup()

    def get_json(self, path):
        try:
            with urlopen(self.base + path, timeout=3) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def test_liveness_is_separate_from_readiness_and_worker_health(self):
        status, body = self.get_json("/live")
        self.assertEqual(status, 200)
        self.assertEqual(body, {"status": "alive"})

        status, body = self.get_json("/ready")
        self.assertEqual(status, 503)
        self.assertEqual(body["components"]["database"], "healthy")
        self.assertEqual(body["components"]["worker"], "unhealthy")

        worker_spec = importlib.util.spec_from_file_location(
            "generated_health_worker", self.root / "worker.py"
        )
        worker = importlib.util.module_from_spec(worker_spec)
        worker_spec.loader.exec_module(worker)
        worker.initialize()

        status, body = self.get_json("/ready")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ready")
        self.assertEqual(body["components"]["worker"], "healthy")

    def test_queue_backlog_and_stuck_jobs_degrade_readiness_without_leaking_data(self):
        worker_spec = importlib.util.spec_from_file_location(
            "generated_health_worker_backlog", self.root / "worker.py"
        )
        worker = importlib.util.module_from_spec(worker_spec)
        worker_spec.loader.exec_module(worker)
        worker.initialize()
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            db.executemany(
                "INSERT INTO jobs(task,payload,status,created_at) VALUES (?,?,?,?)",
                [("private_task", '{"customer":"private"}', "queued", 1.0)] * 101,
            )
            db.execute(
                "INSERT INTO jobs(task,payload,status,started_at) VALUES (?,?,?,?)",
                ("private_task", '{"secret":"do-not-return"}', "running", 1.0),
            )

        status, report = self.get_json("/health/details")
        self.assertEqual(status, 200)
        self.assertEqual(report["metrics"]["queued_jobs"], 101)
        self.assertEqual(report["metrics"]["stuck_jobs"], 1)
        self.assertEqual(report["components"]["queue"], "degraded")
        self.assertNotIn("private", json.dumps(report))
        self.assertNotIn("do-not-return", json.dumps(report))

        status, ready = self.get_json("/ready")
        self.assertEqual(status, 503)
        self.assertEqual(ready["status"], "unready")

    def test_generated_health_sources_compile(self):
        compile(self.package["files"]["app.py"], "app.py", "exec")
        compile(self.package["files"]["worker.py"], "worker.py", "exec")
        self.assertIn("/ready", self.package["files"]["app.py"])
        self.assertIn("runtime_heartbeats", self.package["files"]["worker.py"])


if __name__ == "__main__":
    unittest.main()
