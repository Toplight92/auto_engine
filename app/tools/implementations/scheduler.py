"""Safe local scheduling implementation for Auto Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

SUPPORTED_OPERATIONS = {
    "schedule_once",
    "schedule_recurring",
    "cancel",
}


def _validate_timestamp(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A non-empty ISO-8601 timestamp is required.")

    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Invalid ISO-8601 timestamp.") from exc

    return value


def execute_scheduler(**kwargs: Any) -> Dict[str, Any]:
    """Create or manage local schedule definitions.

    This implementation does not start background jobs or execute tasks.
    """

    operation = str(kwargs.get("operation", "")).strip().lower()

    if operation not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported scheduler operation: {operation}")

    if operation == "cancel":
        schedule_id = kwargs.get("schedule_id")

        if not isinstance(schedule_id, str) or not schedule_id.strip():
            return {
                "success": False,
                "status": "failed",
                "error": "A schedule_id is required for cancel operations.",
            }

        return {
            "success": True,
            "status": "cancelled",
            "execution_mode": "local_reference",
            "schedule_id": schedule_id,
            "executed": False,
        }

    task = kwargs.get("task")
    if not isinstance(task, str) or not task.strip():
        return {
            "success": False,
            "status": "failed",
            "error": "A task description is required.",
        }

    if operation == "schedule_once":
        run_at = _validate_timestamp(kwargs.get("run_at"))

        return {
            "success": True,
            "status": "scheduled",
            "execution_mode": "local_reference",
            "schedule_type": "once",
            "task": task,
            "run_at": run_at,
            "executed": False,
            "timezone": "UTC",
        }

    interval_seconds = kwargs.get("interval_seconds")

    if not isinstance(interval_seconds, int) or interval_seconds <= 0:
        raise ValueError("interval_seconds must be a positive integer.")

    start_at = kwargs.get("start_at")
    if start_at is not None:
        start_at = _validate_timestamp(start_at)

    return {
        "success": True,
        "status": "scheduled",
        "execution_mode": "local_reference",
        "schedule_type": "recurring",
        "task": task,
        "interval_seconds": interval_seconds,
        "start_at": start_at,
        "executed": False,
        "timezone": "UTC",
    }


def register_scheduler_implementation(executor: Any) -> None:
    """Register the scheduler implementation."""

    executor.register_implementation(
        "scheduler",
        execute_scheduler,
    )
