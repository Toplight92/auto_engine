"""Add safe liveness, readiness and worker/queue health to generated runtimes."""

from __future__ import annotations


def apply_client_runtime_health(files: dict[str, str]) -> None:
    """Patch generated API/worker source with bounded, payload-free health signals."""
    app = files["app.py"]
    app = app.replace(
        "import json, os, re, sqlite3\n",
        "import json, os, re, sqlite3, time\n",
        1,
    )
    app = app.replace(
        'd.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT \\'queued\\', attempt_count INTEGER DEFAULT 0, result_json TEXT, error_message TEXT)")',
        'd.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT \\'queued\\', attempt_count INTEGER DEFAULT 0, result_json TEXT, error_message TEXT, created_at REAL DEFAULT 0, started_at REAL)")',
        1,
    )
    app = app.replace(
        'if "error_message" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN error_message TEXT")\n',
        'if "error_message" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN error_message TEXT")\n'
        '    if "created_at" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN created_at REAL DEFAULT 0")\n'
        '    if "started_at" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN started_at REAL")\n'
        '    d.execute("UPDATE jobs SET created_at=? WHERE created_at IS NULL OR created_at=0",(time.time(),))\n'
        '    d.execute("CREATE TABLE IF NOT EXISTS runtime_heartbeats(worker_id TEXT PRIMARY KEY,last_seen REAL NOT NULL)")\n',
        1,
    )
    health_anchor = "class API(BaseHTTPRequestHandler):\n"
    health_code = '''def runtime_health():
    now=time.time()
    metrics={"queued_jobs":0,"oldest_queued_seconds":0,"stuck_jobs":0,"worker_last_seen_seconds":None}
    components={"database":"unhealthy","worker":"unhealthy","queue":"unknown"}
    try:
        d=dbopen()
        d.execute("SELECT 1").fetchone()
        metrics["queued_jobs"]=d.execute("SELECT COUNT(*) FROM jobs WHERE status='queued'").fetchone()[0]
        oldest=d.execute("SELECT MIN(created_at) FROM jobs WHERE status='queued'").fetchone()[0]
        metrics["oldest_queued_seconds"]=max(0,int(now-oldest)) if oldest else 0
        metrics["stuck_jobs"]=d.execute("SELECT COUNT(*) FROM jobs WHERE status='running' AND started_at IS NOT NULL AND started_at<=?",(now-300,)).fetchone()[0]
        last_seen=d.execute("SELECT MAX(last_seen) FROM runtime_heartbeats").fetchone()[0]
        d.close()
        components["database"]="healthy"
        if last_seen is not None:
            metrics["worker_last_seen_seconds"]=max(0,int(now-last_seen))
        components["worker"]="healthy" if last_seen is not None and last_seen>=now-15 else "unhealthy"
        components["queue"]="healthy" if metrics["queued_jobs"]<100 and metrics["stuck_jobs"]==0 else "degraded"
    except Exception:
        components["database"]="unhealthy"
    ready=all(components[name]=="healthy" for name in ("database","worker","queue"))
    return {
        "status":"ready" if ready else "unready",
        "components":components,
        "metrics":metrics,
        "thresholds":{"worker_heartbeat_seconds":15,"queued_jobs_max":99,"stuck_job_seconds":300},
    }, ready


'''
    if health_anchor not in app:
        raise ValueError("Generated API health insertion point was not found.")
    app = app.replace(health_anchor, health_code + health_anchor, 1)
    old_health = '''        if self.path=="/health":
            try: d=dbopen(); d.execute("SELECT 1"); d.close(); self.reply(200,{"status":"healthy"})
            except Exception: self.reply(503,{"status":"unhealthy"})
            return
'''
    new_health = '''        if self.path=="/live":
            self.reply(200,{"status":"alive"})
            return
        if self.path=="/health":
            try: d=dbopen(); d.execute("SELECT 1"); d.close(); self.reply(200,{"status":"healthy"})
            except Exception: self.reply(503,{"status":"unhealthy"})
            return
        if self.path in ("/ready","/health/details"):
            report, ready=runtime_health()
            if self.path=="/health/details":
                self.reply(200 if report["components"]["database"]=="healthy" else 503,report)
            else:
                self.reply(200 if ready else 503,report)
            return
'''
    if old_health not in app:
        raise ValueError("Generated API /health route was not found.")
    app = app.replace(old_health, new_health, 1)
    files["app.py"] = app

    worker = files["worker.py"]
    worker = worker.replace(
        "import json, os, sqlite3, time\n",
        "import json, os, socket, sqlite3, time\n",
        1,
    )
    worker = worker.replace(
        'd.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT \\'queued\\', attempt_count INTEGER DEFAULT 0, result_json TEXT, error_message TEXT)")',
        'd.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT \\'queued\\', attempt_count INTEGER DEFAULT 0, result_json TEXT, error_message TEXT, created_at REAL DEFAULT 0, started_at REAL)")',
        1,
    )
    worker = worker.replace(
        'if "error_message" not in columns:\n  d.execute("ALTER TABLE jobs ADD COLUMN error_message TEXT")\n',
        'if "error_message" not in columns:\n  d.execute("ALTER TABLE jobs ADD COLUMN error_message TEXT")\n'
        ' if "created_at" not in columns:\n  d.execute("ALTER TABLE jobs ADD COLUMN created_at REAL DEFAULT 0")\n'
        ' if "started_at" not in columns:\n  d.execute("ALTER TABLE jobs ADD COLUMN started_at REAL")\n'
        ' d.execute("UPDATE jobs SET created_at=? WHERE created_at IS NULL OR created_at=0",(time.time(),))\n'
        ' d.execute("CREATE TABLE IF NOT EXISTS runtime_heartbeats(worker_id TEXT PRIMARY KEY,last_seen REAL NOT NULL)")\n',
        1,
    )
    worker = worker.replace(
        ' d.commit(); d.close()\ndef run_once():\n',
        ' d.commit(); d.close()\n heartbeat()\ndef heartbeat():\n worker_id=os.environ.get("CLIENT_WORKER_ID",socket.gethostname()+":"+str(os.getpid()))\n d=dbopen()\n d.execute("CREATE TABLE IF NOT EXISTS runtime_heartbeats(worker_id TEXT PRIMARY KEY,last_seen REAL NOT NULL)")\n d.execute("INSERT INTO runtime_heartbeats(worker_id,last_seen) VALUES (?,?) ON CONFLICT(worker_id) DO UPDATE SET last_seen=excluded.last_seen",(worker_id,time.time()))\n d.commit(); d.close()\ndef run_once():\n heartbeat()\n',
        1,
    )
    worker = worker.replace(
        'd.execute("UPDATE jobs SET status=\\'running\\',attempt_count=COALESCE(attempt_count,0)+1 WHERE id=? AND status=\\'queued\\'",(jid,))',
        'd.execute("UPDATE jobs SET status=\\'running\\',attempt_count=COALESCE(attempt_count,0)+1,started_at=? WHERE id=? AND status=\\'queued\\'",(time.time(),jid))',
        1,
    )
    worker = worker.replace(
        'd.execute("UPDATE jobs SET status=?,result_json=?,error_message=? WHERE id=? AND status=\\'running\\'",(status,result_json,error_message,jid))',
        'd.execute("UPDATE jobs SET status=?,result_json=?,error_message=?,started_at=NULL WHERE id=? AND status=\\'running\\'",(status,result_json,error_message,jid))',
        1,
    )
    files["worker.py"] = worker
