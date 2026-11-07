"""Tests for the safe scheduler implementation."""

import unittest

from app.tools.implementations.scheduler import execute_scheduler


class SchedulerTests(unittest.TestCase):
    """Verify deterministic local schedule management."""

    def test_schedule_once(self):
        result = execute_scheduler(
            operation="schedule_once",
            task="Generate daily report",
            run_at="2026-09-12T09:00:00Z",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "scheduled")
        self.assertEqual(result["schedule_type"], "once")
        self.assertFalse(result["executed"])

    def test_schedule_recurring(self):
        result = execute_scheduler(
            operation="schedule_recurring",
            task="Check incoming work",
            interval_seconds=3600,
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["schedule_type"], "recurring")
        self.assertEqual(result["interval_seconds"], 3600)
        self.assertFalse(result["executed"])

    def test_schedule_recurring_with_start_time(self):
        result = execute_scheduler(
            operation="schedule_recurring",
            task="Run workflow",
            interval_seconds=900,
            start_at="2026-09-12T10:00:00Z",
        )

        self.assertTrue(result["success"])
        self.assertEqual(
            result["start_at"],
            "2026-09-12T10:00:00Z",
        )

    def test_cancel_schedule(self):
        result = execute_scheduler(
            operation="cancel",
            schedule_id="schedule-123",
        )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "cancelled")
        self.assertFalse(result["executed"])

    def test_schedule_requires_task(self):
        result = execute_scheduler(
            operation="schedule_once",
            run_at="2026-09-12T09:00:00Z",
        )

        self.assertFalse(result["success"])
        self.assertIn("task", result["error"])

    def test_invalid_timestamp_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_scheduler(
                operation="schedule_once",
                task="Run task",
                run_at="not-a-timestamp",
            )

    def test_invalid_interval_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_scheduler(
                operation="schedule_recurring",
                task="Run task",
                interval_seconds=0,
            )

    def test_unsupported_operation_is_rejected(self):
        with self.assertRaises(ValueError):
            execute_scheduler(
                operation="execute_python",
                task="unsafe",
            )


if __name__ == "__main__":
    unittest.main()
