"""Persistent SQLite-backed scheduler with controlled tool dispatch."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
import json, os, sqlite3, threading, uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Optional

FORBIDDEN_TARGETS = {"scheduler", "workflow_engine"}
OPERATIONS = {"schedule_once", "schedule_recurring", "cancel", "list", "run_due"}

def _utc():
    return datetime.now(timezone.utc)

def _parse_time(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be an ISO-8601 timestamp.")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{label} must be a valid ISO-8601 timestamp.") from exc
    if result.tzinfo is None:
        raise ValueError(f"{label} must include a timezone.")
    return result.astimezone(timezone.utc).isoformat()

class SQLiteScheduleStore:
    def __init__(self, path=None):
        configured = path or os.getenv("AUTO_ENGINE_SCHEDULER_DB")
        self.path = Path(configured).expanduser() if configured else Path(__file__).resolve().parents[2] / "runtime" / "scheduler.sqlite3"
        if self.path.is_symlink() or self.path.parent.is_symlink():
            raise ValueError("Scheduler database path cannot traverse symbolic links.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        with self.connect() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs (
                id TEXT PRIMARY KEY, task TEXT NOT NULL, tool TEXT NOT NULL, args TEXT NOT NULL,
                kind TEXT NOT NULL, interval INTEGER, due TEXT NOT NULL, status TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL, updated TEXT NOT NULL,
                error TEXT, result TEXT)""")
            db.execute("CREATE INDEX IF NOT EXISTS jobs_due ON jobs(status,due)")
            # A process may stop after claiming a job. Re-queue it on startup;
            # this is at-least-once delivery, so target actions should be idempotent.
            now=_utc().isoformat()
            db.execute("UPDATE jobs SET status='scheduled',due=?,updated=?,error=? WHERE status='running'",
                       (now,now,"Recovered after worker restart; execution may be repeated."))
    @contextmanager
    def connect(self):
        db=sqlite3.connect(str(self.path),timeout=10,isolation_level=None)
        try:
            db.row_factory=sqlite3.Row
            db.execute("PRAGMA busy_timeout=10000")
            db.execute("PRAGMA journal_mode=WAL")
            yield db
        finally:
            db.close()
    def create(self, task, tool, args, kind, due, interval):
        sid=uuid.uuid4().hex; now=_utc().isoformat()
        with self.lock, self.connect() as db:
            db.execute("INSERT INTO jobs(id,task,tool,args,kind,interval,due,status,created,updated) VALUES(?,?,?,?,?,?,?,'scheduled',?,?)",
                       (sid,task,tool,json.dumps(args,separators=(",",":"),ensure_ascii=False),kind,interval,due,now,now))
        return {"schedule_id":sid,"task":task,"tool_name":tool,"schedule_type":kind,"next_run_at":due,"status":"scheduled"}
    def cancel(self, sid):
        with self.lock, self.connect() as db:
            cur=db.execute("UPDATE jobs SET status='cancelled',updated=? WHERE id=? AND status='scheduled'",(_utc().isoformat(),sid))
            if cur.rowcount: return {"success":True,"status":"cancelled","schedule_id":sid}
            row=db.execute("SELECT status FROM jobs WHERE id=?",(sid,)).fetchone()
        return {"success":False,"status":row["status"] if row else "not_found","error":"Only a pending scheduled job can be cancelled."}
    def list(self,status=None,limit=100):
        if status and status not in {"scheduled","running","completed","failed","cancelled"}: raise ValueError("Invalid status filter.")
        limit=max(1,min(int(limit),500))
        with self.lock, self.connect() as db:
            rows=db.execute("SELECT * FROM jobs"+(" WHERE status=?" if status else "")+" ORDER BY created DESC LIMIT ?",((status,limit) if status else (limit,))).fetchall()
        return [{"schedule_id":r["id"],"task":r["task"],"tool_name":r["tool"],"schedule_type":r["kind"],"interval_seconds":r["interval"],"next_run_at":r["due"],"status":r["status"],"attempts":r["attempts"],"last_error":r["error"],"last_result":json.loads(r["result"]) if r["result"] else None} for r in rows]
    def claim(self):
        now=_utc().isoformat()
        with self.lock, self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row=db.execute("SELECT * FROM jobs WHERE status='scheduled' AND due<=? ORDER BY due LIMIT 1",(now,)).fetchone()
            if row is None: db.execute("COMMIT"); return None
            db.execute("UPDATE jobs SET status='running',attempts=attempts+1,updated=? WHERE id=? AND status='scheduled'",(now,row["id"]))
            job=dict(row); job["attempts"]+=1; db.execute("COMMIT"); return job
    def finish(self,job,success,message=""):
        now=_utc(); summary=json.dumps({"success":success,"message":str(message)[:1000]})
        with self.lock, self.connect() as db:
            if success and job["kind"]=="recurring":
                due=(now+timedelta(seconds=job["interval"])).isoformat()
                db.execute("UPDATE jobs SET status='scheduled',due=?,updated=?,error=NULL,result=? WHERE id=? AND status='running'",(due,now.isoformat(),summary,job["id"]))
            elif not success and job["attempts"]<3:
                due=(now+timedelta(seconds=min(60*2**(job["attempts"]-1),3600))).isoformat()
                db.execute("UPDATE jobs SET status='scheduled',due=?,updated=?,error=?,result=? WHERE id=? AND status='running'",(due,now.isoformat(),str(message)[:1000],summary,job["id"]))
            else:
                db.execute("UPDATE jobs SET status=?,updated=?,error=?,result=? WHERE id=? AND status='running'",("completed" if success else "failed",now.isoformat(),None if success else str(message)[:1000],summary,job["id"]))

class SchedulerService:
    def __init__(self,executor,store=None):
        self.executor=executor; self.store=store or SQLiteScheduleStore(); self.stop_event=threading.Event(); self.thread=None
    def schedule(self,task,tool_name,arguments,kind,run_at=None,interval_seconds=None):
        if not isinstance(task,str) or not task.strip() or len(task)>240: raise ValueError("task must contain 1 to 240 characters.")
        if not isinstance(tool_name,str) or not tool_name.strip() or tool_name in FORBIDDEN_TARGETS: raise ValueError("A registered non-recursive tool_name is required.")
        tool=self.executor.registry.get(tool_name)
        if tool is None or not tool.enabled or not self.executor.has_implementation(tool_name): raise ValueError("Target must be an enabled tool with a registered implementation.")
        if str(tool.metadata.get("production_ready","")).lower() not in {"true","yes","1"}: raise ValueError("Target tool is not marked production-ready.")
        if not isinstance(arguments,dict): raise ValueError("arguments must be a JSON object.")
        encoded=json.dumps(arguments,ensure_ascii=False)
        if len(encoded.encode())>65536: raise ValueError("Scheduled arguments exceed 64 KB.")
        forbidden={"approval","approvals","approval_granted","connection_factory","password","token","api_key","secret","authorization","execution_context"}
        def contains_forbidden(value):
            if isinstance(value, dict):
                return any(str(k).lower() in forbidden or contains_forbidden(v) for k,v in value.items())
            if isinstance(value, list):
                return any(contains_forbidden(v) for v in value)
            return False
        if contains_forbidden(arguments): raise ValueError("Credentials and approval/context objects cannot be scheduled.")
        if kind=="once":
            due=_parse_time(run_at,"run_at")
            if datetime.fromisoformat(due)<=_utc(): raise ValueError("run_at must be in the future.")
            interval=None
        else:
            if isinstance(interval_seconds,bool) or not isinstance(interval_seconds,int) or interval_seconds<60: raise ValueError("interval_seconds must be an integer of at least 60.")
            due=_parse_time(run_at,"start_at") if run_at else _utc().isoformat(); interval=interval_seconds
        return self.store.create(task.strip(),tool_name,arguments,kind,due,interval)
    def run_due(self,limit=20):
        processed=[]
        for _ in range(max(1,min(int(limit),100))):
            job=self.store.claim()
            if not job: break
            try:
                args=json.loads(job["args"]); result=self.executor.execute(job["tool"],**args)
                out=result.output if isinstance(result.output,dict) else {}
                success=bool(result.success and out.get("success") is not False and str(out.get("status","")).lower() not in {"failed","error","pending","simulated"} and str(out.get("execution_mode","")).lower() not in {"simulation","simulated","reference"})
                message="" if success else (result.error or out.get("error") or "Scheduled action did not complete successfully.")
            except Exception as exc:
                success=False; message=str(exc)
            self.store.finish(job,success,message)
            processed.append({"schedule_id":job["id"],"success":success})
        return {"success":True,"status":"processed","processed_count":len(processed),"jobs":processed}
    def start(self):
        if self.thread and self.thread.is_alive(): return
        self.stop_event.clear(); self.thread=threading.Thread(target=self._worker,name="auto-engine-scheduler",daemon=True); self.thread.start()
    def _worker(self):
        try: poll=max(1,min(int(os.getenv("AUTO_ENGINE_SCHEDULER_POLL_SECONDS","5")),30))
        except ValueError: poll=5
        while not self.stop_event.is_set():
            try: self.run_due()
            except Exception: pass
            self.stop_event.wait(poll)
    def stop(self):
        self.stop_event.set()
        if self.thread and self.thread.is_alive(): self.thread.join(timeout=2)

def execute_scheduler(*, _service=None, **kwargs):
    if _service is None: raise RuntimeError("Scheduler service is not initialized.")
    op=str(kwargs.get("operation","")).lower()
    if op not in OPERATIONS: raise ValueError("Unsupported scheduler operation.")
    if op in {"schedule_once","schedule_recurring"}:
        kind="once" if op=="schedule_once" else "recurring"
        result=_service.schedule(kwargs.get("task"),kwargs.get("tool_name"),kwargs.get("arguments",{}),kind,kwargs.get("run_at") if kind=="once" else kwargs.get("start_at"),kwargs.get("interval_seconds"))
        return {"success":True,**result,"execution_mode":"persistent_local"}
    if op=="cancel": return _service.store.cancel(str(kwargs.get("schedule_id","")))
    if op=="list": return {"success":True,"status":"listed","jobs":_service.store.list(kwargs.get("status"),kwargs.get("limit",100))}
    return _service.run_due(kwargs.get("limit",20))

def register_scheduler_implementation(executor):
    service=SchedulerService(executor)
    executor.register_implementation("scheduler",lambda **kwargs: execute_scheduler(_service=service,**kwargs))
    service.start()
