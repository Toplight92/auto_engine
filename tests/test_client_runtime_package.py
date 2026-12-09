import unittest
import tempfile
import importlib.util
import os
import sys
import sqlite3
from pathlib import Path
from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_runtime_package import build_client_runtime_package, write_client_runtime_package
class PackageTests(unittest.TestCase):
 def make(self,scheduled=False):
  return build_client_runtime_manifest(project_id="client-42",client_name="Example",required_capabilities=["workflow_engine"],integrations=[{"system":"CRM","token":"secret-do-not-copy"}],workflow_trigger="recurring schedule" if scheduled else "manual")
 def test_isolated_package_and_secret_exclusion(self):
  p=build_client_runtime_package(self.make()); self.assertFalse(p["production_ready"]); self.assertFalse(p["auto_engine_runtime_dependency"]); self.assertIn("app.py",p["files"]); self.assertIn("worker.py",p["files"]); self.assertNotIn("scheduler.py",p["files"]); self.assertNotIn("secret-do-not-copy","".join(p["files"].values())); self.assertNotIn("app.core.","".join(p["files"].values()))
 def test_scheduler_added_only_for_scheduled_project(self):
  p=build_client_runtime_package(self.make(True)); self.assertIn("scheduler.py",p["files"]); self.assertIn("scheduler:",p["files"]["docker-compose.yml"])
 def test_token_and_localhost_defaults(self):
  p=build_client_runtime_package(self.make()); self.assertIn("CLIENT_API_TOKEN",p["files"]["app.py"]); self.assertIn("127.0.0.1:8080:8080",p["files"]["docker-compose.yml"])
 def test_unimplemented_handlers_do_not_fake_success(self):
  p=build_client_runtime_package(self.make()); self.assertIn("NotImplementedError",p["files"]["tasks.py"]); self.assertIn('status="failed"',p["files"]["worker.py"])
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
   written=write_client_runtime_package(package,target)
   self.assertTrue((written/"app.py").is_file())
   self.assertTrue((written/"docker-compose.yml").is_file())
   with self.assertRaises(FileExistsError): write_client_runtime_package(package,target)
 def test_export_rejects_path_traversal(self):
  package=build_client_runtime_package(self.make())
  package["files"]["../outside"]="bad"
  with tempfile.TemporaryDirectory() as root:
   with self.assertRaises(ValueError): write_client_runtime_package(package,Path(root)/"client")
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

if __name__=="__main__": unittest.main()
