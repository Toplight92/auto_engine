"""Tests for the restricted Docker upgrade sandbox."""

from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from app.upgrade.isolated_sandbox import IsolatedSandboxRunner


IMAGE = "python:3.12-slim@sha256:" + ("a" * 64)


class IsolatedSandboxRunnerTests(unittest.TestCase):
    def setUp(self):
        self.runner = IsolatedSandboxRunner(timeout_seconds=30)
        self.temp_dir = tempfile.TemporaryDirectory()
        self.artifact_dir = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_rejects_mutable_image_tag(self):
        result = self.runner.run_tests(
            str(self.artifact_dir),
            image="python:3.12-slim",
        )

        self.assertFalse(result.available)
        self.assertFalse(result.executed)
        self.assertTrue(result.quarantined)
        self.assertIn("sha256 digest", result.reason)

    @patch("app.upgrade.isolated_sandbox.shutil.which", return_value=None)
    def test_quarantines_when_docker_is_unavailable(self, _mock_which):
        result = self.runner.run_tests(
            str(self.artifact_dir),
            image=IMAGE,
        )

        self.assertFalse(result.available)
        self.assertFalse(result.executed)
        self.assertTrue(result.quarantined)

    @patch("app.upgrade.isolated_sandbox.shutil.which", return_value="/usr/bin/docker")
    @patch("app.upgrade.isolated_sandbox.subprocess.run")
    def test_quarantines_when_pinned_image_is_not_cached(self, mock_run, _mock_which):
        mock_run.return_value = subprocess.CompletedProcess(
            args=["docker", "image", "inspect", IMAGE],
            returncode=1,
            stdout="",
            stderr="not found",
        )

        result = self.runner.run_tests(
            str(self.artifact_dir),
            image=IMAGE,
        )

        self.assertTrue(result.available)
        self.assertFalse(result.executed)
        self.assertTrue(result.quarantined)
        self.assertEqual(mock_run.call_count, 1)

    @patch("app.upgrade.isolated_sandbox.shutil.which", return_value="/usr/bin/docker")
    @patch("app.upgrade.isolated_sandbox.subprocess.run")
    def test_runs_tests_with_network_disabled_and_read_only_artifact(self, mock_run, _mock_which):
        mock_run.side_effect = [
            subprocess.CompletedProcess(args=["docker", "image", "inspect", IMAGE], returncode=0, stdout="[]", stderr=""),
            subprocess.CompletedProcess(args=["docker", "run"], returncode=0, stdout="3 passed", stderr=""),
        ]

        result = self.runner.run_tests(
            str(self.artifact_dir),
            image=IMAGE,
        )

        self.assertTrue(result.available)
        self.assertTrue(result.executed)
        self.assertTrue(result.passed)
        self.assertFalse(result.quarantined)
        self.assertEqual(result.exit_code, 0)

        command = mock_run.call_args_list[1].args[0]
        self.assertIn("--network=none", command)
        self.assertIn("--read-only", command)
        self.assertIn("--cap-drop=ALL", command)
        self.assertIn("--pull=never", command)
        self.assertIn("--user=65534:65534", command)
        self.assertIn("readonly", command[command.index("--mount") + 1])

    @patch("app.upgrade.isolated_sandbox.shutil.which", return_value="/usr/bin/docker")
    @patch("app.upgrade.isolated_sandbox.subprocess.run")
    def test_quarantines_when_isolated_tests_fail(self, mock_run, _mock_which):
        mock_run.side_effect = [
            subprocess.CompletedProcess(args=["docker", "image", "inspect", IMAGE], returncode=0, stdout="[]", stderr=""),
            subprocess.CompletedProcess(args=["docker", "run"], returncode=1, stdout="", stderr="test failed"),
        ]

        result = self.runner.run_tests(
            str(self.artifact_dir),
            image=IMAGE,
        )

        self.assertTrue(result.executed)
        self.assertFalse(result.passed)
        self.assertTrue(result.quarantined)
        self.assertEqual(result.exit_code, 1)

    @patch("app.upgrade.isolated_sandbox.shutil.which", return_value="/usr/bin/docker")
    @patch("app.upgrade.isolated_sandbox.subprocess.run")
    def test_quarantines_when_isolated_tests_time_out(self, mock_run, _mock_which):
        mock_run.side_effect = [
            subprocess.CompletedProcess(args=["docker", "image", "inspect", IMAGE], returncode=0, stdout="[]", stderr=""),
            subprocess.TimeoutExpired(cmd=["docker", "run"], timeout=30, output="still running"),
        ]

        result = self.runner.run_tests(
            str(self.artifact_dir),
            image=IMAGE,
        )

        self.assertTrue(result.executed)
        self.assertFalse(result.passed)
        self.assertTrue(result.quarantined)
        self.assertIn("timed out", result.reason)

    def test_rejects_missing_artifact_directory(self):
        missing = self.artifact_dir / "missing"
        result = self.runner.run_tests(
            str(missing),
            image=IMAGE,
        )

        self.assertFalse(result.executed)
        self.assertTrue(result.quarantined)


if __name__ == "__main__":
    unittest.main()
