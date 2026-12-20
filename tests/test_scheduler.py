"""Tests for persistent scheduler storage and controlled execution."""
import tempfile, time, unittest
from datetime import datetime,timedelta,timezone
from pathlib import Path
from app.tools.executor import ToolExecutor
from app.tools.registry import ToolDefinition,ToolRegistry
from app.tools.implementations.scheduler import SQLiteScheduleStore,SchedulerService

class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.registry=ToolRegistry(); self.executor=ToolExecutor(registry=self.registry)
        self.registry.register(ToolDefinition(name="report",description="Local report",category="test",metadata={"production_ready":"true"}))
        self.calls=[]; self.executor.register_implementation("report",lambda value:self.calls.append(value) or {"success":True,"status":"completed"})
        self.path=Path(self.temp.name)/"jobs.sqlite3"; self.store=SQLiteScheduleStore(self.path); self.service=SchedulerService(self.executor,self.store)
    def test_job_survives_store_restart(self):
        due=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
        job=self.service.schedule("Report","report",{"value":1},"once",due)
        self.assertEqual(SQLiteScheduleStore(self.path).list()[0]["schedule_id"],job["schedule_id"])
    def test_due_recurring_job_executes_and_reschedules(self):
        self.service.schedule("Repeat","report",{"value":7},"recurring",interval_seconds=60)
        result=self.service.run_due()
        self.assertEqual(result["processed_count"],1); self.assertEqual(self.calls,[7])
        self.assertEqual(self.store.list()[0]["status"],"scheduled")
    def test_one_time_job_executes_and_completes(self):
        due=(datetime.now(timezone.utc)+timedelta(seconds=1)).isoformat()
        job=self.service.schedule("Once","report",{"value":4},"once",due); time.sleep(1.05); self.service.run_due()
        found=next(x for x in self.store.list() if x["schedule_id"]==job["schedule_id"])
        self.assertEqual(found["status"],"completed"); self.assertEqual(self.calls,[4])
    def test_interrupted_job_is_recovered_after_restart(self):
        due=(datetime.now(timezone.utc)+timedelta(minutes=5)).isoformat()
        job=self.service.schedule("Interrupted","report",{"value":9},"once",due)
        with self.store.connect() as db:
            db.execute("UPDATE jobs SET status='running' WHERE id=?",(job["schedule_id"],))
        reopened=SQLiteScheduleStore(self.path)
        recovered=next(x for x in reopened.list() if x["schedule_id"]==job["schedule_id"])
        self.assertEqual(recovered["status"],"scheduled")
        self.assertIn("may be repeated",recovered["last_error"])

    def test_cancel_pending_job(self):
        due=(datetime.now(timezone.utc)+timedelta(minutes=1)).isoformat()
        job=self.service.schedule("Cancel","report",{},"once",due)
        self.assertEqual(self.store.cancel(job["schedule_id"])["status"],"cancelled")
    def test_unregistered_or_unready_target_rejected(self):
        with self.assertRaises(ValueError): self.service.schedule("Bad","missing",{},"recurring",interval_seconds=60)
    def test_recursive_scheduler_target_rejected(self):
        with self.assertRaises(ValueError): self.service.schedule("Loop","scheduler",{},"recurring",interval_seconds=60)
    def test_credentials_and_approval_payloads_rejected(self):
        for key in ("token","password","approval","connection_factory","execution_context"):
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.service.schedule("Bad","report",{key:"secret"},"recurring",interval_seconds=60)
    def test_approval_gated_target_does_not_execute(self):
        self.registry.get("report").requires_approval=True; called=[]
        self.executor.register_implementation("report",lambda:called.append(True),replace=True)
        self.service.schedule("Gated","report",{},"recurring",interval_seconds=60)
        self.service.run_due(); self.assertEqual(called,[])
    def test_naive_timestamp_rejected(self):
        with self.assertRaises(ValueError): self.service.schedule("Bad","report",{},"once","2026-12-10T09:00:00")
    def test_short_interval_rejected(self):
        with self.assertRaises(ValueError): self.service.schedule("Fast","report",{},"recurring",interval_seconds=5)

if __name__=="__main__": unittest.main()
