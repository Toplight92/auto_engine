"""Add bounded recovery for interrupted client runtime jobs."""

from __future__ import annotations


def apply_client_runtime_resilience(files: dict[str, str]) -> None:
    """Give generated workers bounded crash recovery and transient DB retries."""
    worker = files["worker.py"]
    recovery_settings = """MAX_JOB_ATTEMPTS=max(1,min(10,int(os.environ.get("CLIENT_MAX_JOB_ATTEMPTS","3"))))
STALE_JOB_SECONDS=max(300,min(3600,int(os.environ.get("CLIENT_STALE_JOB_SECONDS","900"))))
"""
    if "MAX_JOB_ATTEMPTS=" not in worker:
        contract_anchor = "CONTRACT_REQUIRED=True\\n"
        if contract_anchor in worker:
            worker = worker.replace(contract_anchor, contract_anchor + recovery_settings, 1)
        else:
            contract_anchor = "CONTRACT_REQUIRED=False\\n"
            if contract_anchor not in worker:
                raise ValueError("Generated worker contract setting insertion point was not found.")
            worker = worker.replace(contract_anchor, contract_anchor + recovery_settings, 1)
    worker = worker.replace(
        """def initialize():
""",
        """def recover_interrupted_jobs(d):
 now=time.time()
 stale_before=now-STALE_JOB_SECONDS
 d.execute(
  "UPDATE jobs SET status=CASE WHEN COALESCE(attempt_count,0)>=? THEN 'failed' ELSE 'queued' END,"
  "error_message=CASE WHEN COALESCE(attempt_count,0)>=? THEN ? ELSE ? END,started_at=NULL "
  "WHERE status='running' AND COALESCE(started_at,0)<=?",
  (MAX_JOB_ATTEMPTS,MAX_JOB_ATTEMPTS,"worker_lease_expired: retry limit reached",
   "worker_lease_expired: recovered after worker interruption",stale_before)
 )
 d.execute(
  "UPDATE jobs SET status='failed',error_message=?,started_at=NULL "
  "WHERE status='queued' AND COALESCE(attempt_count,0)>=?",
  ("worker_retry_limit_reached",MAX_JOB_ATTEMPTS)
 )
def initialize():
""",
        1,
    )
    worker = worker.replace(
        """ d.execute("UPDATE jobs SET status='queued' WHERE status='running'")
 d.commit(); d.close()
""",
        """ recover_interrupted_jobs(d)
 d.commit(); d.close()
""",
        1,
    )
    worker = worker.replace(
        """  d.execute("BEGIN IMMEDIATE")
  row=d.execute("SELECT id,task,payload FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
""",
        """  d.execute("BEGIN IMMEDIATE")
  recover_interrupted_jobs(d)
  d.commit()
  d.execute("BEGIN IMMEDIATE")
  row=d.execute("SELECT id,task,payload FROM jobs WHERE status='queued' AND COALESCE(attempt_count,0)<? ORDER BY id LIMIT 1",(MAX_JOB_ATTEMPTS,)).fetchone()
""",
        1,
    )
    worker = worker.replace(
        """def run():
 initialize()
 while True:
  if not run_once(): time.sleep(2)
if __name__=="__main__": run()
""",
        """def run():
 delay=1
 while True:
  try:
   initialize()
   break
  except (sqlite3.Error,OSError):
   print("Runtime database unavailable during startup; retrying.",flush=True)
   time.sleep(delay)
   delay=min(delay*2,30)
 delay=1
 while True:
  try:
   if not run_once():
    time.sleep(2)
   else:
    delay=1
  except sqlite3.Error:
   print("Runtime database temporarily unavailable; retrying.",flush=True)
   time.sleep(delay)
   delay=min(delay*2,30)
if __name__=="__main__": run()
""",
        1,
    )
    required = (
        "def recover_interrupted_jobs(d):",
        "MAX_JOB_ATTEMPTS=",
        "STALE_JOB_SECONDS=",
        "worker_lease_expired",
        "Runtime database temporarily unavailable; retrying.",
    )
    if any(token not in worker for token in required):
        raise ValueError("Generated worker recovery instrumentation could not be applied completely.")
    files["worker.py"] = worker
