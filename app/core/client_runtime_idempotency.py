"""Add request-level idempotency to generated client runtime job submissions."""

from __future__ import annotations


def apply_client_runtime_idempotency(files: dict[str, str]) -> None:
    """Make keyed job/workflow retries return the original job instead of duplicating it."""
    app = files["app.py"]
    # Health instrumentation adds time to this import before idempotency runs.
    # Handle that composed import first, while retaining compatibility with the
    # uninstrumented template.
    app = app.replace(
        "import json, os, re, sqlite3, time\\n",
        "import hashlib, json, os, re, sqlite3, time\\n",
        1,
    )
    app = app.replace(
        "import json, os, re, sqlite3\\n",
        "import hashlib, json, os, re, sqlite3\\n",
        1,
    )
    app = app.replace(
        '    d.execute("CREATE TABLE IF NOT EXISTS schedules(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, interval INTEGER, due REAL, enabled INTEGER DEFAULT 1)")\n',
        '    d.execute("CREATE TABLE IF NOT EXISTS schedules(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, interval INTEGER, due REAL, enabled INTEGER DEFAULT 1)")\n'
        '    d.execute("CREATE TABLE IF NOT EXISTS idempotency_records(request_key TEXT PRIMARY KEY, request_hash TEXT NOT NULL, job_id INTEGER NOT NULL)")\n',
        1,
    )
    app = app.replace(
        '            x=json.loads(self.rfile.read(n))\n',
        '''            raw=self.rfile.read(n)
            x=json.loads(raw)
            idempotency_key=self.headers.get("Idempotency-Key")
            if idempotency_key is not None:
                if self.path=="/schedules": return self.reply(400,{"error":"idempotency_not_supported_for_schedules"})
                if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}",idempotency_key):
                    return self.reply(400,{"error":"invalid_idempotency_key"})
            request_hash=hashlib.sha256(self.path.encode("utf-8")+b"\\0"+raw).hexdigest()
''',
        1,
    )
    old_workflow = '''                d=dbopen()
                c=d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",("__workflow__",json.dumps(workflow_payload)))
                d.commit(); d.close()
                return self.reply(202,{"job_id":c.lastrowid,"status":"queued","workflow":True})
'''
    new_workflow = '''                d=dbopen()
                d.execute("BEGIN IMMEDIATE")
                if idempotency_key is not None:
                    prior=d.execute("SELECT request_hash,job_id FROM idempotency_records WHERE request_key=?",(idempotency_key,)).fetchone()
                    if prior is not None:
                        d.close()
                        if prior[0]!=request_hash: return self.reply(409,{"error":"idempotency_key_reused_with_different_request"})
                        return self.reply(202,{"job_id":prior[1],"status":"queued","workflow":True,"duplicate":True})
                c=d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",("__workflow__",json.dumps(workflow_payload)))
                if idempotency_key is not None:
                    d.execute("INSERT INTO idempotency_records(request_key,request_hash,job_id) VALUES (?,?,?)",(idempotency_key,request_hash,c.lastrowid))
                d.commit(); d.close()
                return self.reply(202,{"job_id":c.lastrowid,"status":"queued","workflow":True})
'''
    if old_workflow not in app:
        raise ValueError("Generated workflow submission insertion point was not found.")
    app = app.replace(old_workflow, new_workflow, 1)
    old_jobs = '''            d=dbopen()
            if self.path=="/jobs":
                c=d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",(task,json.dumps(payload))); result={"job_id":c.lastrowid,"status":"queued"}
            else:
'''
    new_jobs = '''            d=dbopen()
            if self.path=="/jobs":
                d.execute("BEGIN IMMEDIATE")
                if idempotency_key is not None:
                    prior=d.execute("SELECT request_hash,job_id FROM idempotency_records WHERE request_key=?",(idempotency_key,)).fetchone()
                    if prior is not None:
                        d.close()
                        if prior[0]!=request_hash: return self.reply(409,{"error":"idempotency_key_reused_with_different_request"})
                        return self.reply(202,{"job_id":prior[1],"status":"queued","duplicate":True})
                c=d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",(task,json.dumps(payload)))
                if idempotency_key is not None:
                    d.execute("INSERT INTO idempotency_records(request_key,request_hash,job_id) VALUES (?,?,?)",(idempotency_key,request_hash,c.lastrowid))
                result={"job_id":c.lastrowid,"status":"queued"}
            else:
'''
    if old_jobs not in app:
        raise ValueError("Generated job submission insertion point was not found.")
    app = app.replace(old_jobs, new_jobs, 1)
    required = (
        "CREATE TABLE IF NOT EXISTS idempotency_records",
        "Idempotency-Key",
        "idempotency_key_reused_with_different_request",
        "hashlib.sha256",
    )
    if any(token not in app for token in required):
        raise ValueError("Generated API idempotency instrumentation could not be applied completely.")
    files["app.py"] = app
