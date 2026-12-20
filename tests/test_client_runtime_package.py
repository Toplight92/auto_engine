import unittest
import tempfile
import importlib.util
import os
import sys
import sqlite3
import json
from pathlib import Path
from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package, write_client_runtime_package
from app.memory.project_memory import ProjectMemory
class PackageTests(unittest.TestCase):
 def make(self,scheduled=False):
  return build_client_runtime_manifest(project_id="client-42",client_name="Example",required_capabilities=["workflow_engine"],integrations=[{"system":"CRM","token":"secret-do-not-copy"}],workflow_trigger="recurring schedule" if scheduled else "manual")
 def test_isolated_package_and_secret_exclusion(self):
  p=build_client_runtime_package(self.make()); self.assertFalse(p["production_ready"]); self.assertFalse(p["auto_engine_runtime_dependency"]); self.assertIn("app.py",p["files"]); self.assertIn("worker.py",p["files"]); self.assertNotIn("scheduler.py",p["files"]); self.assertNotIn("secret-do-not-copy","".join(p["files"].values())); self.assertNotIn("app.core.","".join(p["files"].values()))
 def test_scheduler_added_only_for_scheduled_project(self):
  p=build_client_runtime_package(self.make(True)); self.assertIn("scheduler.py",p["files"]); self.assertIn("scheduler:",p["files"]["docker-compose.yml"])
 def test_token_and_localhost_defaults(self):
  p=build_client_runtime_package(self.make()); self.assertIn("CLIENT_API_TOKEN",p["files"]["app.py"]); self.assertIn("127.0.0.1:8080:8080",p["files"]["docker-compose.yml"])
 def test_allowlisted_client_tasks_and_unknown_task_failure(self):
  p=build_client_runtime_package(self.make())
  scope={}
  exec(compile(p["files"]["tasks.py"],"tasks.py","exec"),scope)
  self.assertEqual(scope["handle"]("count_records",{"records":[{"id":1},{"id":2}]}),{"count":2})
  self.assertEqual(scope["handle"]("validate_required_fields",{"data":{"email":"a"},"required_fields":["email","name"]}),{"valid":False,"missing_fields":["name"]})
  self.assertEqual(scope["handle"]("map_fields",{"record":{"first":"Ada"},"mapping":{"first":"name"}}),{"record":{"name":"Ada"}})
  with self.assertRaises(ValueError): scope["handle"]("unknown_task",{})
  with self.assertRaises(ValueError): scope["handle"]("render_template",{"template":"{user.__class__}","values":{"user":"x"}})

 def test_worker_persists_success_and_failure_results(self):
  p=build_client_runtime_package(self.make())
  with tempfile.TemporaryDirectory() as root:
   root=Path(root)
   (root/"tasks.py").write_text(p["files"]["tasks.py"])
   worker_path=root/"worker.py"; worker_path.write_text(p["files"]["worker.py"])
   db_path=str(root/"client.sqlite3")
   with sqlite3.connect(db_path) as d:
    d.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT 'queued')")
    d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",("count_records",json.dumps({"records":[1,2,3]})))
    d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",("not_supported","{}"))
   previous=os.environ.get("CLIENT_DATABASE_PATH"); os.environ["CLIENT_DATABASE_PATH"]=db_path
   sys.path.insert(0,root.as_posix())
   try:
    spec=importlib.util.spec_from_file_location("generated_client_worker_results",worker_path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    module.initialize()
    self.assertTrue(module.run_once()); self.assertTrue(module.run_once())
   finally:
    sys.path.remove(root.as_posix())
    if previous is None: os.environ.pop("CLIENT_DATABASE_PATH",None)
    else: os.environ["CLIENT_DATABASE_PATH"]=previous
   with sqlite3.connect(db_path) as d:
    rows=d.execute("SELECT status,result_json,error_message,attempt_count FROM jobs ORDER BY id").fetchall()
   self.assertEqual(rows[0][0],"completed")
   self.assertEqual(json.loads(rows[0][1]),{"count":3})
   self.assertIsNone(rows[0][2]); self.assertEqual(rows[0][3],1)
   self.assertEqual(rows[1][0],"failed")
   self.assertIn("Unsupported client task",rows[1][2])
   self.assertIsNone(rows[1][1])
 def test_rejects_wrong_manifest_and_unsafe_namespace(self):
  with self.assertRaises(ValueError): build_client_runtime_package({"deployment":{"mode":"shared"}})
  m=self.make(); m["tenant_namespace"]="../../"; 
  with self.assertRaises(ValueError): build_client_runtime_package(m)

 def test_generated_python_files_compile(self):
  package=build_client_runtime_package(self.make(True))
  for name,content in package["files"].items():
   if name.endswith(".py"): compile(content,name,"exec")
 def test_export_writes_package_without_overwriting(self):
  package=build_client_runtime_package(self.make())
  with tempfile.TemporaryDirectory() as root:
   target=Path(root)/"client-42"
   memory=ProjectMemory(base_dir=Path(root)/"store")
   written=write_client_runtime_package(
    package,target,write_coordinator=memory.write_coordinator
   )
   exported=Path(written["directory"])
   self.assertTrue((exported/"app.py").is_file())
   self.assertTrue((exported/"docker-compose.yml").is_file())
   with self.assertRaises(FileExistsError):
    write_client_runtime_package(
     package,target,write_coordinator=memory.write_coordinator
    )
 def test_export_rejects_path_traversal(self):
  package=build_client_runtime_package(self.make())
  package["files"]["../outside"]="bad"
  with tempfile.TemporaryDirectory() as root:
   memory=ProjectMemory(base_dir=Path(root)/"store")
   with self.assertRaises(ValueError):
    write_client_runtime_package(
     package,Path(root)/"client",write_coordinator=memory.write_coordinator
    )
   self.assertFalse((Path(root)/"outside").exists())

 def test_worker_recovers_interrupted_jobs_on_restart(self):
  package=build_client_runtime_package(self.make())
  with tempfile.TemporaryDirectory() as root:
   worker_path=Path(root)/"worker.py"
   (Path(root)/"tasks.py").write_text("def handle(task_name, payload): pass\n")
   worker_path.write_text(package["files"]["worker.py"])
   db_path=str(Path(root)/"client.sqlite3")
   with sqlite3.connect(db_path) as d:
    d.execute("CREATE TABLE jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT 'queued')")
    d.execute("INSERT INTO jobs(task,payload,status) VALUES ('send_email','{}','running')")
    d.execute("INSERT INTO jobs(task,payload,status) VALUES ('create_report','{}','queued')")
   previous=os.environ.get("CLIENT_DATABASE_PATH")
   os.environ["CLIENT_DATABASE_PATH"]=db_path
   sys.path.insert(0,root)
   try:
    spec=importlib.util.spec_from_file_location("generated_client_worker",worker_path)
    module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    module.initialize()
   finally:
    sys.path.remove(root)
    if previous is None: os.environ.pop("CLIENT_DATABASE_PATH",None)
    else: os.environ["CLIENT_DATABASE_PATH"]=previous
   with sqlite3.connect(db_path) as d:
    rows=d.execute("SELECT status,attempt_count FROM jobs ORDER BY id").fetchall()
   self.assertEqual(rows,[("queued",0),("queued",0)])

 def test_generated_job_status_api_authentication_and_results(self):
  package=build_client_runtime_package(self.make())
  with tempfile.TemporaryDirectory() as root:
   root=Path(root)
   app_path=root/"app.py"
   app_path.write_text(package["files"]["app.py"])
   db_path=str(root/"client.sqlite3")
   previous_token=os.environ.get("CLIENT_API_TOKEN")
   previous_db=os.environ.get("CLIENT_DATABASE_PATH")
   os.environ["CLIENT_API_TOKEN"]="test-client-runtime-token"
   os.environ["CLIENT_DATABASE_PATH"]=db_path
   try:
    spec=importlib.util.spec_from_file_location("generated_client_api_status",app_path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.dbopen().close()
    with sqlite3.connect(db_path) as d:
     d.execute(
      "INSERT INTO jobs(task,payload,status,attempt_count,result_json) VALUES (?,?,?,?,?)",
      ("count_records",'{"records":[1,2]}',"completed",1,'{"count":2}')
     )
    from http.server import ThreadingHTTPServer
    from threading import Thread
    server=ThreadingHTTPServer(("127.0.0.1",0),module.API)
    thread=Thread(target=server.serve_forever,daemon=True)
    thread.start()
    base=f"http://127.0.0.1:{server.server_address[1]}"
    try:
     import urllib.error
     import urllib.request
     request=urllib.request.Request(base+"/jobs/1")
     with self.assertRaises(urllib.error.HTTPError) as unauthorized:
      urllib.request.urlopen(request,timeout=3)
     self.assertEqual(unauthorized.exception.code,401)
     authorized=urllib.request.Request(
      base+"/jobs/1",headers={"Authorization":"Bearer test-client-runtime-token"}
     )
     with urllib.request.urlopen(authorized,timeout=3) as response:
      self.assertEqual(response.status,200)
      body=json.loads(response.read().decode())
     self.assertEqual(body,{
      "job_id":1,"task_name":"count_records","status":"completed",
      "attempt_count":1,"result":{"count":2},"error":None
     })
     missing=urllib.request.Request(
      base+"/jobs/999",headers={"Authorization":"Bearer test-client-runtime-token"}
     )
     with self.assertRaises(urllib.error.HTTPError) as not_found:
      urllib.request.urlopen(missing,timeout=3)
     self.assertEqual(not_found.exception.code,404)
    finally:
     server.shutdown()
     thread.join(timeout=3)
     server.server_close()
   finally:
    if previous_token is None: os.environ.pop("CLIENT_API_TOKEN",None)
    else: os.environ["CLIENT_API_TOKEN"]=previous_token
    if previous_db is None: os.environ.pop("CLIENT_DATABASE_PATH",None)
    else: os.environ["CLIENT_DATABASE_PATH"]=previous_db

if __name__=="__main__": unittest.main()
