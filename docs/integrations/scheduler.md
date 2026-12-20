# Auto Engine Scheduler

The scheduler stores job definitions and execution state in SQLite. Jobs survive process restarts. While the application process is alive, a daemon worker polls for due jobs and dispatches them through the registered `ToolExecutor`.

## Configuration
- `AUTO_ENGINE_SCHEDULER_DB`: optional SQLite database path; default `runtime/scheduler.sqlite3`.
- `AUTO_ENGINE_SCHEDULER_POLL_SECONDS`: worker poll interval, clamped to 1–30 seconds; default 5.

## Operations
- `schedule_once`: requires task, registered `tool_name`, JSON-object `arguments`, and timezone-aware future ISO-8601 `run_at`.
- `schedule_recurring`: same action fields plus `interval_seconds` of at least 60; optional timezone-aware `start_at`.
- `list`, `cancel`, and `run_due`.

Only enabled, implemented, production-ready tools can be scheduled. Scheduler/workflow recursion is blocked. Credentials, approval objects, and execution context are rejected from persisted arguments. Each invocation passes through `ToolExecutor`; approval-gated target tools remain blocked without their own normal execution approval. The scheduler never manufactures approval.

One-time jobs complete after success. Recurring jobs are rescheduled from completion time. Failures retry up to three attempts with bounded exponential delay, then become failed. SQLite transactions serialize local job claims. Jobs left in `running` state after a process restart are re-queued automatically. This is **at-least-once** delivery: if a process stopped after the target action succeeded but before its result was saved, the action may run again. Scheduled target actions should therefore be idempotent.

## Deployment boundary
This is a **persistent single-process/local scheduler**, not a distributed scheduler. Jobs persist across restarts, but do not execute while the host process is stopped. Multiple independent application instances sharing one database are not supported yet. Production multi-instance use needs a shared queue/database, lease recovery, monitoring, and deployment-specific worker lifecycle management.
