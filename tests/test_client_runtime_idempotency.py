import importlib.util
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError

from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package


class ClientRuntimeIdempotencyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        manifest = build_client_runtime_manifest(
            project_id="idempotency-project",
            project_code="AE-2026-000433",
            client_name="Idempotency Test",
            required_capabilities=["workflow_engine"],
        )
        package = build_client_runtime_package(manifest)
        for name, content in package["files"].items():
            (self.root / name).write_text(content, encoding="utf-8")
        self.previous = {
            key: os.environ.get(key)
            for key in ("CLIENT_API_TOKEN", "CLIENT_DATABASE_PATH")
        }
        os.environ["CLIENT_API_TOKEN"] = "idempotency-test-token-123456789"
        os.environ["CLIENT_DATABASE_PATH"] = str(self.root / "client.sqlite3")
        self.old_path = list(sys.path)
        self.old_bytecode = sys.dont_write_bytecode
        sys.path.insert(0, str(self.root))
        sys.dont_write_bytecode = True
        spec = importlib.util.spec_from_file_location("generated_idempotency_api", self.root / "app.py")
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

    def post_job(self, payload, key=None):
        headers = {
            "Authorization": "Bearer " + os.environ["CLIENT_API_TOKEN"],
            "Content-Type": "application/json",
        }
        if key is not None:
            headers["Idempotency-Key"] = key
        request = Request(
            self.base + "/jobs",
            data=json.dumps(payload, separators=(",", ":")).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=5) as response:
                return response.status, json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    def job_count(self):
        with sqlite3.connect(os.environ["CLIENT_DATABASE_PATH"]) as db:
            return db.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

    def test_same_key_and_same_request_returns_original_job(self):
        payload = {"task_name": "count_records", "payload": {"records": [1, 2, 3]}}
        first = self.post_job(payload, "request-0001")
        second = self.post_job(payload, "request-0001")
        self.assertEqual(first[0], 202)
        self.assertEqual(second[0], 202)
        self.assertEqual(first[1]["job_id"], second[1]["job_id"])
        self.assertTrue(second[1]["duplicate"])
        self.assertEqual(self.job_count(), 1)

    def test_reusing_key_with_different_request_returns_conflict(self):
        first = self.post_job(
            {"task_name": "count_records", "payload": {"records": [1]}},
            "request-0002",
        )
        second = self.post_job(
            {"task_name": "count_records", "payload": {"records": [1, 2]}},
            "request-0002",
        )
        self.assertEqual(first[0], 202)
        self.assertEqual(second[0], 409)
        self.assertEqual(second[1]["error"], "idempotency_key_reused_with_different_request")
        self.assertEqual(self.job_count(), 1)

    def test_requests_without_key_keep_existing_distinct_submission_behavior(self):
        payload = {"task_name": "count_records", "payload": {"records": [1]}}
        first = self.post_job(payload)
        second = self.post_job(payload)
        self.assertEqual(first[0], 202)
        self.assertEqual(second[0], 202)
        self.assertNotEqual(first[1]["job_id"], second[1]["job_id"])
        self.assertEqual(self.job_count(), 2)

    def test_invalid_key_is_rejected_and_schedule_key_is_not_silently_ignored(self):
        status, body = self.post_job(
            {"task_name": "count_records", "payload": {"records": []}},
            "bad key",
        )
        self.assertEqual(status, 400)
        self.assertEqual(body["error"], "invalid_idempotency_key")

        headers = {
            "Authorization": "Bearer " + os.environ["CLIENT_API_TOKEN"],
            "Content-Type": "application/json",
            "Idempotency-Key": "schedule-0001",
        }
        request = Request(
            self.base + "/schedules",
            data=json.dumps({
                "task_name": "count_records",
                "payload": {"records": []},
                "interval_seconds": 60,
            }).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=5) as response:
                result = (response.status, json.loads(response.read().decode("utf-8")))
        except HTTPError as exc:
            result = (exc.code, json.loads(exc.read().decode("utf-8")))
        self.assertEqual(result[0], 400)
        self.assertEqual(result[1]["error"], "idempotency_not_supported_for_schedules")

    def test_concurrent_retries_with_same_key_create_only_one_job(self):
        payload = {"task_name": "count_records", "payload": {"records": [1, 2]}}
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: self.post_job(payload, "request-concurrent-1"), range(6)))
        self.assertTrue(all(status == 202 for status, _ in results))
        ids = {body["job_id"] for _, body in results}
        self.assertEqual(len(ids), 1)
        self.assertEqual(self.job_count(), 1)

    def test_generated_api_compiles_and_exposes_idempotency(self):
        source = (self.root / "app.py").read_text(encoding="utf-8")
        compile(source, "app.py", "exec")
        self.assertIn("idempotency_records", source)
        self.assertIn("Idempotency-Key", source)


if __name__ == "__main__":
    unittest.main()
