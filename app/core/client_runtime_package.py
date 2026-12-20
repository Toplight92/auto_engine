"""Build a standalone, per-client runtime scaffold."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from typing import Any

from app.core.client_task_contract import PROJECT_CODE_PATTERN, RUNTIME_TASK_SCHEMAS
from app.core.client_runtime_health import apply_client_runtime_health
from app.core.client_runtime_resilience import apply_client_runtime_resilience
from app.core.client_runtime_idempotency import apply_client_runtime_idempotency
from app.core.client_runtime_backup_policy import apply_client_runtime_backup_policy
from app.core.client_runtime_lifecycle_controls import apply_client_runtime_lifecycle
from app.core.client_runtime_integrations import apply_client_runtime_integrations
from app.core.client_runtime_twilio import apply_client_runtime_twilio
from app.core.client_runtime_postgres import apply_client_runtime_postgres
from app.core.client_runtime_email import apply_client_runtime_email


def _validate_task_contract(manifest: dict[str, Any], contract: Any) -> dict[str, Any]:
    """Validate and normalize an approved declarative task contract."""
    if not isinstance(contract, dict):
        raise ValueError("A client task contract must be an object.")
    project_id = manifest.get("project_id")
    project_code = manifest.get("project_code")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("A task contract requires a manifest project_id.")
    if not isinstance(project_code, str) or not PROJECT_CODE_PATTERN.fullmatch(project_code):
        raise ValueError("A task contract requires a valid manifest project_code.")
    if contract.get("schema_version") != "1.0":
        raise ValueError("Unsupported client task contract schema version.")
    if contract.get("project_id") != project_id or contract.get("project_code") != project_code:
        raise ValueError("Client task contract project identity does not match the runtime manifest.")
    if contract.get("workflow_approved") is not True:
        raise PermissionError("Client runtime packages require an explicitly approved workflow.")
    if contract.get("contract_status") != "ready":
        raise ValueError("An incomplete client task contract cannot be packaged as runnable.")
    if contract.get("execution_enabled") is not False:
        raise ValueError("Task contract execution must remain disabled until separate authorization.")
    if contract.get("unmapped_workflow_steps") != []:
        raise ValueError("Client task contracts cannot contain unmapped workflow steps.")
    definitions = contract.get("task_definitions")
    if not isinstance(definitions, list) or not definitions:
        raise ValueError("A ready client task contract must contain at least one task definition.")
    normalized = []
    seen: set[str] = set()
    for definition in definitions:
        if not isinstance(definition, dict):
            raise ValueError("Client task contract contains an invalid task definition.")
        step_id = definition.get("step_id")
        task_name = definition.get("task_name")
        dependencies = definition.get("depends_on", [])
        if not isinstance(step_id, str) or not step_id.strip() or step_id != step_id.strip() or step_id in seen:
            raise ValueError("Client task contract contains a missing or duplicate step_id.")
        if not isinstance(task_name, str) or task_name not in RUNTIME_TASK_SCHEMAS:
            raise ValueError("Client task contract contains a task outside the runtime allowlist.")
        if task_name == "hubspot_crm" and "hubspot" not in {
            item.strip().casefold() for item in manifest.get("integrations", [])
            if isinstance(item, str)
        }:
            raise ValueError("HubSpot CRM task requires an explicit HubSpot integration in the runtime manifest.")
        if task_name == "twilio_messaging" and "twilio" not in {
            item.strip().casefold() for item in manifest.get("integrations", [])
            if isinstance(item, str)
        }:
            raise ValueError("Twilio messaging task requires an explicit Twilio integration in the runtime manifest.")
        if task_name == "postgres_database" and not {
            item.strip().casefold() for item in manifest.get("integrations", [])
            if isinstance(item, str)
        }.intersection({"postgres", "postgresql"}):
            raise ValueError("PostgreSQL task requires an explicit PostgreSQL integration in the runtime manifest.")
        if task_name == "email_message" and "email" not in {
            item.strip().casefold() for item in manifest.get("integrations", [])
            if isinstance(item, str)
        }:
            raise ValueError("Email task requires an explicit email integration in the runtime manifest.")
        if definition.get("payload_schema") != RUNTIME_TASK_SCHEMAS[task_name]:
            raise ValueError("Client task payload schema does not match the trusted runtime schema.")
        if not isinstance(dependencies, list) or any(
            not isinstance(item, str) or item not in seen for item in dependencies
        ):
            raise ValueError("Client task dependencies must refer only to earlier task definitions.")
        if not isinstance(definition.get("requires_human_approval", False), bool):
            raise ValueError("Client task approval flag must be boolean.")
        if task_name in {"hubspot_crm", "twilio_messaging", "postgres_database", "email_message"} and definition.get("requires_human_approval") is not True:
            raise ValueError("External provider integration tasks require explicit human approval.")
        on_error = definition.get("on_error", "Stop dependent actions and escalate.")
        if not isinstance(on_error, str):
            raise ValueError("Client task on_error guidance must be text.")
        normalized.append({
            "step_id": step_id,
            "name": str(definition.get("name", step_id)),
            "task_name": task_name,
            "payload_schema": RUNTIME_TASK_SCHEMAS[task_name],
            "depends_on": list(dependencies),
            "requires_human_approval": definition.get("requires_human_approval", False),
            "on_error": on_error,
        })
        seen.add(step_id)
    return {
        "schema_version": "1.0",
        "project_id": project_id,
        "project_code": project_code,
        "workflow_approved": True,
        "contract_status": "ready",
        "task_definitions": normalized,
        "unmapped_workflow_steps": [],
        "execution_enabled": False,
        "note": "Declarative contract only. Execution requires separate authorization and independent deployment validation.",
    }


def build_client_runtime_package(
    manifest: dict[str, Any], *, task_contract: dict[str, Any] | None = None
) -> dict[str, Any]:
    if not isinstance(manifest, dict) or manifest.get("deployment", {}).get("mode") != "independent_client_runtime":
        raise ValueError("An independent client runtime manifest is required.")
    namespace = manifest.get("tenant_namespace", "")
    if not isinstance(namespace, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,62}", namespace):
        raise ValueError("Unsafe client namespace.")
    validated_contract = _validate_task_contract(manifest, task_contract) if task_contract is not None else None
    scheduled = any(isinstance(x, dict) and x.get("name") == "client_scheduler" and x.get("required") for x in manifest.get("runtime_services", []))
    tasks = r'''"""Small, explicit and safe built-in client task handlers."""
from string import Formatter

ALLOWED_TASKS = frozenset({"validate_required_fields", "count_records", "filter_records", "map_fields", "render_template", "hubspot_crm", "twilio_messaging", "postgres_database", "email_message"})

def handle(task_name, payload):
    if task_name not in ALLOWED_TASKS:
        raise ValueError(f"Unsupported client task: {task_name}")
    if not isinstance(payload, dict):
        raise ValueError("Task payload must be an object.")
    if task_name == "validate_required_fields":
        data, required = payload.get("data"), payload.get("required_fields")
        if not isinstance(data, dict) or not isinstance(required, list) or not all(isinstance(x, str) and x for x in required):
            raise ValueError("Expected data object and required_fields string list.")
        missing = [field for field in required if field not in data or data[field] is None or data[field] == ""]
        return {"valid": not missing, "missing_fields": missing}
    if task_name == "count_records":
        records = payload.get("records")
        if not isinstance(records, list):
            raise ValueError("records must be a list.")
        return {"count": len(records)}
    if task_name == "filter_records":
        records, field = payload.get("records"), payload.get("field")
        if not isinstance(records, list) or not isinstance(field, str) or not field:
            raise ValueError("Expected records list and non-empty field.")
        return {"records": [row for row in records if isinstance(row, dict) and row.get(field) == payload.get("equals")]}
    if task_name == "map_fields":
        record, mapping = payload.get("record"), payload.get("mapping")
        if not isinstance(record, dict) or not isinstance(mapping, dict) or not mapping or not all(isinstance(k, str) and isinstance(v, str) for k, v in mapping.items()):
            raise ValueError("Expected record object and string-to-string mapping.")
        return {"record": {target: record[source] for source, target in mapping.items() if source in record}}
    if task_name == "render_template":
        template, values = payload.get("template"), payload.get("values")
        if not isinstance(template, str) or not isinstance(values, dict) or not all(isinstance(k, str) for k in values):
            raise ValueError("Expected template string and values object.")
        parsed = list(Formatter().parse(template))
        fields = [name for _, name, _, _ in parsed if name]
        if any(not name.isidentifier() for name in fields):
            raise ValueError("Template fields must be simple identifiers.")
        if any(conversion or format_spec for _, name, format_spec, conversion in parsed if name):
            raise ValueError("Template conversions and format specifications are not supported.")
        if not set(fields).issubset(values):
            raise ValueError("Template contains values that were not supplied.")
        return {"text": template.format_map(values)}
    if task_name == "hubspot_crm":
        try:
            from integrations import execute_hubspot_crm
        except ImportError as exc:
            raise ValueError("HubSpot CRM integration is not included in this client runtime.") from exc
        return execute_hubspot_crm(**payload)
    if task_name == "twilio_messaging":
        try:
            from twilio_adapter import execute_twilio_messaging
        except ImportError as exc:
            raise ValueError("Twilio messaging integration is not included in this client runtime.") from exc
        return execute_twilio_messaging(**payload)
    if task_name == "postgres_database":
        try:
            from postgres_adapter import execute_postgres_database
        except ImportError as exc:
            raise ValueError("PostgreSQL integration is not included in this client runtime.") from exc
        return execute_postgres_database(**payload)
    if task_name == "email_message":
        try:
            from email_adapter import execute_client_email
        except ImportError as exc:
            raise ValueError("Email integration is not included in this client runtime.") from exc
        return execute_client_email(**payload)
    raise ValueError(f"Unsupported client task: {task_name}")
'''
    authorization = r'''"""Verify client-controlled signed execution authorization."""
import hashlib
import hmac
import json
from pathlib import Path


def _runtime_package_digest(root):
    root = Path(root)
    try:
        manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
        entries = manifest.get("files")
        if not isinstance(entries, list):
            return None
        expected = set()
        hashed = []
        for entry in entries:
            if not isinstance(entry, dict):
                return None
            filename = entry.get("filename")
            if not isinstance(filename, str) or filename in ("", ".", "..", "manifest.json") or "/" in filename or "\\" in filename:
                return None
            if filename == "execution-authorization.json":
                continue
            path = root / filename
            if path.is_symlink() or not path.is_file() or filename in expected:
                return None
            data = path.read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if len(data) != entry.get("size_bytes") or digest != entry.get("sha256"):
                return None
            expected.add(filename)
            hashed.append({"filename": filename, "sha256": digest})
        secret_env = root / ".env"
        if secret_env.exists() and (secret_env.is_symlink() or not secret_env.is_file()):
            return None
        actual = {item.name for item in root.iterdir() if item.name not in ("manifest.json", "execution-authorization.json", ".env")}
        if actual != expected:
            return None
        canonical = json.dumps(sorted(hashed, key=lambda item: item["filename"]), sort_keys=True, separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(canonical).hexdigest()
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError):
        return None


def execution_authorized(contract_path, authorization_path, contract, key):
    if not isinstance(key, str) or len(key) < 32 or key.lower().startswith("replace-with"):
        return False
    if not isinstance(contract, dict) or contract.get("execution_enabled") is not True:
        return False
    try:
        contract_file = Path(contract_path)
        authorization_file = Path(authorization_path)
        manifest_file = contract_file.parent / "manifest.json"
        if contract_file.is_symlink() or authorization_file.is_symlink() or manifest_file.is_symlink():
            return False
        authorization = json.loads(authorization_file.read_text(encoding="utf-8"))
        contract_digest = hashlib.sha256(contract_file.read_bytes()).hexdigest()
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), list):
            return False
        if (
            manifest.get("package_status") != "generated_scaffold"
            or manifest.get("project_id") != contract.get("project_id")
            or manifest.get("project_code") != contract.get("project_code")
            or manifest.get("task_contract_execution_enabled") is not True
        ):
            return False
        auth_entries = [
            item for item in manifest.get("files", [])
            if isinstance(item, dict) and item.get("filename") == "execution-authorization.json"
        ]
        if len(auth_entries) != 1:
            return False
        authorization_bytes = authorization_file.read_bytes()
        if (
            len(authorization_bytes) != auth_entries[0].get("size_bytes")
            or hashlib.sha256(authorization_bytes).hexdigest() != auth_entries[0].get("sha256")
        ):
            return False
        validation_file = contract_file.parent / "deployment-validation.json"
        if validation_file.is_symlink() or not validation_file.is_file():
            return False
        validation_bytes = validation_file.read_bytes()
        validation_digest = hashlib.sha256(validation_bytes).hexdigest()
        validation = json.loads(validation_bytes.decode("utf-8"))
        validation_entries = [
            item for item in manifest.get("files", [])
            if isinstance(item, dict) and item.get("filename") == "deployment-validation.json"
        ]
        required_checks = {
            "project_identity", "client_api_secret", "compose_configuration",
            "runtime_services", "api_health", "api_authentication",
        }
        checks = validation.get("checks") if isinstance(validation, dict) else None
        if (
            len(validation_entries) != 1
            or len(validation_bytes) != validation_entries[0].get("size_bytes")
            or validation_digest != validation_entries[0].get("sha256")
            or validation.get("schema_version") != "1.0"
            or validation.get("status") != "DEPLOYMENT_VALIDATED"
            or validation.get("verified") is not True
            or validation.get("project_id") != contract.get("project_id")
            or validation.get("project_code") != contract.get("project_code")
            or not isinstance(validation.get("auto_engine_disconnected"), dict)
            or validation["auto_engine_disconnected"].get("operator_confirmed") is not True
            or not isinstance(checks, list)
            or any(not isinstance(item, dict) or item.get("passed") is not True for item in checks)
            or not required_checks.issubset({item.get("name") for item in checks if isinstance(item, dict)})
        ):
            return False
        package_digest = _runtime_package_digest(contract_file.parent)
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError, AttributeError):
        return False
    required = {
        "schema_version",
        "project_id",
        "project_code",
        "task_contract_sha256",
        "runtime_package_sha256",
        "deployment_validation_sha256",
        "execution_enabled",
        "authorized_by",
        "approval_reference",
        "deployment_validation_reference",
        "authorized_at",
        "signature",
    }
    if not isinstance(authorization, dict) or set(authorization) != required:
        return False
    if authorization.get("schema_version") != "1.0" or authorization.get("execution_enabled") is not True:
        return False
    if authorization.get("project_id") != contract.get("project_id"):
        return False
    if authorization.get("project_code") != contract.get("project_code"):
        return False
    if authorization.get("task_contract_sha256") != contract_digest:
        return False
    if authorization.get("runtime_package_sha256") != package_digest or package_digest is None:
        return False
    if authorization.get("deployment_validation_sha256") != validation_digest:
        return False
    if authorization.get("deployment_validation_reference") != validation.get("validation_reference"):
        return False
    for field, limit in (
        ("authorized_by", 120),
        ("approval_reference", 256),
        ("deployment_validation_reference", 256),
    ):
        value = authorization.get(field)
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
            return False
    signature = authorization.get("signature")
    if not isinstance(signature, str) or len(signature) != 64:
        return False
    payload = {key: value for key, value in authorization.items() if key != "signature"}
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    expected = hmac.new(key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    return hmac.compare_digest(signature, expected)
'''
    authorize_execution = r'''"""Client-side command to authorize an independently validated runtime."""
import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path


def _key_from_environment_or_dotenv():
    key = os.environ.get("CLIENT_EXECUTION_AUTHORIZATION_KEY", "")
    if key:
        return key
    env_path = Path(".env")
    if env_path.is_file():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("CLIENT_EXECUTION_AUTHORIZATION_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _package_digest(root, entries):
    hashed = []
    expected = set()
    for entry in entries:
        filename = entry.get("filename")
        if filename == "execution-authorization.json":
            continue
        if not isinstance(filename, str) or filename in ("", ".", "..", "manifest.json") or "/" in filename or "\\" in filename:
            raise SystemExit("The package manifest contains an unsafe file entry.")
        path = root / filename
        if path.is_symlink() or not path.is_file() or filename in expected:
            raise SystemExit("The package contains a missing, unsafe, or duplicate file.")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != entry.get("size_bytes") or digest != entry.get("sha256"):
            raise SystemExit("The package must pass its existing integrity manifest before authorization.")
        expected.add(filename)
        hashed.append({"filename": filename, "sha256": digest})
    secret_env = root / ".env"
    auth_file = root / "execution-authorization.json"
    if secret_env.exists() and (secret_env.is_symlink() or not secret_env.is_file()):
        raise SystemExit("The .env secret configuration must be a regular file.")
    if auth_file.exists() and (auth_file.is_symlink() or not auth_file.is_file()):
        raise SystemExit("The execution authorization file must be a regular file.")
    actual = {item.name for item in root.iterdir() if item.name not in ("manifest.json", "execution-authorization.json", ".env")}
    if actual != expected:
        raise SystemExit("The package contains unlisted or missing files.")
    canonical = json.dumps(sorted(hashed, key=lambda item: item["filename"]), sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def main():
    parser = argparse.ArgumentParser(description="Authorize a client runtime after client approval and deployment validation.")
    parser.add_argument("--approved-by", required=True)
    parser.add_argument("--approval-reference", required=True)
    parser.add_argument("--deployment-validation-reference", required=True)
    args = parser.parse_args()

    key = _key_from_environment_or_dotenv()
    if len(key) < 32 or key.lower().startswith("replace-with"):
        raise SystemExit("CLIENT_EXECUTION_AUTHORIZATION_KEY must be a real random secret of at least 32 characters, not the example placeholder.")
    root = Path(".")
    contract_path = root / "task-contract.json"
    manifest_path = root / "manifest.json"
    if (
        not contract_path.is_file()
        or not manifest_path.is_file()
        or contract_path.is_symlink()
        or manifest_path.is_symlink()
    ):
        raise SystemExit("task-contract.json and manifest.json must be regular files.")
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    validation_path = root / "deployment-validation.json"
    if validation_path.is_symlink() or not validation_path.is_file():
        raise SystemExit("A client-generated deployment-validation.json is required before authorization.")
    validation_bytes = validation_path.read_bytes()
    validation = json.loads(validation_bytes.decode("utf-8"))
    required_checks = {
        "project_identity", "client_api_secret", "compose_configuration",
        "runtime_services", "api_health", "api_authentication",
    }
    checks = validation.get("checks") if isinstance(validation, dict) else None
    if (
        validation.get("schema_version") != "1.0"
        or validation.get("status") != "DEPLOYMENT_VALIDATED"
        or validation.get("verified") is not True
        or validation.get("project_id") != contract.get("project_id")
        or validation.get("project_code") != contract.get("project_code")
        or validation.get("validation_reference") != args.deployment_validation_reference
        or not isinstance(validation.get("auto_engine_disconnected"), dict)
        or validation["auto_engine_disconnected"].get("operator_confirmed") is not True
        or not isinstance(checks, list)
        or any(not isinstance(item, dict) or item.get("passed") is not True for item in checks)
        or not required_checks.issubset({item.get("name") for item in checks if isinstance(item, dict)})
    ):
        raise SystemExit("Deployment validation evidence is incomplete, failed, or does not match this project/reference.")
    if (
        contract.get("workflow_approved") is not True
        or contract.get("contract_status") != "ready"
        or contract.get("unmapped_workflow_steps") != []
    ):
        raise SystemExit("Only a complete, approved task contract can be authorized.")
    if not isinstance(args.approved_by, str) or not args.approved_by.strip() or len(args.approved_by.strip()) > 120:
        raise SystemExit("A valid approver identity is required.")
    if not isinstance(args.approval_reference, str) or not args.approval_reference.strip() or len(args.approval_reference.strip()) > 256:
        raise SystemExit("A client approval reference is required.")
    if not isinstance(args.deployment_validation_reference, str) or not args.deployment_validation_reference.strip() or len(args.deployment_validation_reference.strip()) > 256:
        raise SystemExit("A deployment validation reference is required.")

    contract["execution_enabled"] = True
    contract_bytes = (json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
    contract_path.write_bytes(contract_bytes)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        manifest.get("package_status") != "generated_scaffold"
        or manifest.get("project_id") != contract.get("project_id")
        or manifest.get("project_code") != contract.get("project_code")
    ):
        raise SystemExit("The runtime manifest does not match the approved project identity.")
    entries = {item["filename"]: item for item in manifest.get("files", [])}
    contract_entries = []
    for filename, path in (
        ("task-contract.json", contract_path),
        ("deployment-validation.json", validation_path),
    ):
        data = path.read_bytes()
        entries[filename] = {
            "filename": filename,
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    package_digest = _package_digest(root, list(entries.values()))
    payload = {
        "schema_version": "1.0",
        "project_id": contract["project_id"],
        "project_code": contract["project_code"],
        "task_contract_sha256": hashlib.sha256(contract_bytes).hexdigest(),
        "runtime_package_sha256": package_digest,
        "deployment_validation_sha256": hashlib.sha256(validation_bytes).hexdigest(),
        "execution_enabled": True,
        "authorized_by": args.approved_by.strip(),
        "approval_reference": args.approval_reference.strip(),
        "deployment_validation_reference": args.deployment_validation_reference.strip(),
        "authorized_at": datetime.now(timezone.utc).isoformat(),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    authorization = dict(payload)
    authorization["signature"] = hmac.new(key.encode("utf-8"), canonical, hashlib.sha256).hexdigest()
    authorization_path = root / "execution-authorization.json"
    if authorization_path.is_symlink():
        raise SystemExit("The execution authorization file cannot be a symlink.")
    authorization_path.write_text(
        json.dumps(authorization, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )

    auth_data = authorization_path.read_bytes()
    entries["execution-authorization.json"] = {
        "filename": "execution-authorization.json",
        "size_bytes": len(auth_data),
        "sha256": hashlib.sha256(auth_data).hexdigest(),
    }
    manifest["files"] = sorted(entries.values(), key=lambda item: item["filename"])
    manifest["task_contract_execution_enabled"] = True
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print("Client execution authorization recorded. Rebuild/restart the client runtime to apply it. Keep the authorization key secret.")


if __name__ == "__main__":
    main()
'''
    app = r'''import sys
sys.dont_write_bytecode = True
import json, os, re, sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
DB=os.environ.get("CLIENT_DATABASE_PATH","/data/client.sqlite3")
TOKEN=os.environ.get("CLIENT_API_TOKEN","")
CONTRACT=os.path.join(os.path.dirname(__file__),"task-contract.json")
AUTHORIZATION=os.path.join(os.path.dirname(__file__),"execution-authorization.json")
EXECUTION_KEY=os.environ.get("CLIENT_EXECUTION_AUTHORIZATION_KEY","")
try:
    from authorization import execution_authorized
except ImportError:
    execution_authorized=lambda *args: False
CONTRACT_REQUIRED=False
def schema_matches(value,schema):
    if not isinstance(schema,dict): return False
    kind=schema.get("type")
    if kind=="object":
        if not isinstance(value,dict): return False
        if any(key not in value for key in schema.get("required",[])): return False
        properties=schema.get("properties",{})
        extra=schema.get("additionalProperties",True)
        if extra is False and any(key not in properties for key in value): return False
        for key,item in value.items():
            if key in properties and not schema_matches(item,properties[key]): return False
            if key not in properties and isinstance(extra,dict) and not schema_matches(item,extra): return False
        return True
    if kind=="array":
        if not isinstance(value,list): return False
        item_schema=schema.get("items")
        return item_schema is None or all(schema_matches(item,item_schema) for item in value)
    if kind=="string":
        return isinstance(value,str) and len(value)>=schema.get("minLength",0)
    if kind=="integer":
        return isinstance(value,int) and not isinstance(value,bool)
    if kind=="number":
        return isinstance(value,(int,float)) and not isinstance(value,bool)
    if kind=="boolean":
        return isinstance(value,bool)
    return True
def contract_rejection(step_id,task,payload):
    if not CONTRACT_REQUIRED: return None
    return (409,"workflow_submission_required")
def workflow_rejection(request_data):
    if not CONTRACT_REQUIRED: return (403,"workflow_contract_required")
    if not os.path.isfile(CONTRACT): return (503,"task_contract_missing")
    try:
        with open(CONTRACT,encoding="utf-8") as contract_file: contract=json.load(contract_file)
    except Exception:
        return (503,"task_contract_invalid")
    if contract.get("workflow_approved") is not True or contract.get("contract_status")!="ready" or contract.get("unmapped_workflow_steps")!=[]:
        return (403,"task_contract_not_ready")
    if contract.get("execution_enabled") is not True:
        return (403,"task_execution_disabled")
    if not execution_authorized(CONTRACT,AUTHORIZATION,contract,EXECUTION_KEY):
        return (403,"execution_authorization_missing")
    definitions=contract.get("task_definitions",[])
    if not isinstance(definitions,list) or not definitions:
        return (403,"task_contract_not_ready")
    step_ids=[item.get("step_id") for item in definitions if isinstance(item,dict)]
    if len(step_ids)!=len(definitions) or any(not isinstance(item,str) or not item for item in step_ids) or len(set(step_ids))!=len(step_ids):
        return (503,"task_contract_invalid")
    step_payloads=request_data.get("step_payloads")
    if not isinstance(step_payloads,dict) or set(step_payloads)!=set(step_ids):
        return (400,"invalid_workflow_payloads")
    for definition in definitions:
        step_id=definition["step_id"]
        payload=step_payloads.get(step_id)
        if not isinstance(payload,dict) or not schema_matches(payload,definition.get("payload_schema",{})):
            return (400,"invalid_workflow_payload")
    required_approvals={item["step_id"] for item in definitions if item.get("requires_human_approval") is True}
    approvals=request_data.get("approvals",{})
    if not isinstance(approvals,dict) or set(approvals)!=required_approvals:
        return (400,"invalid_workflow_approvals")
    for step_id in required_approvals:
        record=approvals.get(step_id)
        if (
            not isinstance(record,dict)
            or not isinstance(record.get("approved_by"),str)
            or not record["approved_by"].strip()
            or len(record["approved_by"].strip())>120
            or not isinstance(record.get("approval_reference"),str)
            or not record["approval_reference"].strip()
            or len(record["approval_reference"].strip())>256
        ):
            return (400,"invalid_workflow_approval")
    return None
def dbopen():
    os.makedirs(os.path.dirname(DB),exist_ok=True)
    d=sqlite3.connect(DB,timeout=10)
    d.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT 'queued', attempt_count INTEGER DEFAULT 0, result_json TEXT, error_message TEXT)")
    columns={row[1] for row in d.execute("PRAGMA table_info(jobs)")}
    if "attempt_count" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0")
    if "result_json" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN result_json TEXT")
    if "error_message" not in columns: d.execute("ALTER TABLE jobs ADD COLUMN error_message TEXT")
    d.execute("CREATE TABLE IF NOT EXISTS schedules(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, interval INTEGER, due REAL, enabled INTEGER DEFAULT 1)")
    d.commit()
    return d
class API(BaseHTTPRequestHandler):
    def reply(self,status,obj):
        b=json.dumps(obj).encode(); self.send_response(status); self.send_header("Content-Type","application/json"); self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path=="/health":
            try: d=dbopen(); d.execute("SELECT 1"); d.close(); self.reply(200,{"status":"healthy"})
            except Exception: self.reply(503,{"status":"unhealthy"})
            return
        if not TOKEN or self.headers.get("Authorization")!="Bearer "+TOKEN: return self.reply(401,{"error":"unauthorized"})
        match=re.fullmatch(r"/jobs/([1-9][0-9]*)",self.path)
        if not match: return self.reply(404,{"error":"not_found"})
        d=dbopen()
        row=d.execute("SELECT id,task,status,attempt_count,result_json,error_message FROM jobs WHERE id=?",(int(match.group(1)),)).fetchone()
        d.close()
        if row is None: return self.reply(404,{"error":"job_not_found"})
        jid,task,status,attempts,result,error=row
        self.reply(200,{"job_id":jid,"task_name":task,"status":status,"attempt_count":attempts,"result":json.loads(result) if result else None,"error":error})
    def do_POST(self):
        if not TOKEN or self.headers.get("Authorization")!="Bearer "+TOKEN: return self.reply(401,{"error":"unauthorized"})
        if self.path not in ("/jobs","/schedules","/workflows"): return self.reply(404,{"error":"not_found"})
        try:
            n=int(self.headers.get("Content-Length","0"))
            if n<2 or n>65536: return self.reply(400,{"error":"invalid_size"})
            x=json.loads(self.rfile.read(n))
            if self.path=="/workflows":
                rejection=workflow_rejection(x)
                if rejection is not None: return self.reply(rejection[0],{"error":rejection[1]})
                workflow_payload={"step_payloads":x["step_payloads"],"approvals":x.get("approvals",{})}
                d=dbopen()
                c=d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",("__workflow__",json.dumps(workflow_payload)))
                d.commit(); d.close()
                return self.reply(202,{"job_id":c.lastrowid,"status":"queued","workflow":True})
            task=x.get("task_name"); payload=x.get("payload",{}); step_id=x.get("step_id")
            if not isinstance(task,str) or not task.strip() or len(task)>120 or not isinstance(payload,dict): return self.reply(400,{"error":"invalid_fields"})
            rejection=contract_rejection(step_id,task,payload)
            if rejection is not None: return self.reply(rejection[0],{"error":rejection[1]})
            d=dbopen()
            if self.path=="/jobs":
                c=d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",(task,json.dumps(payload))); result={"job_id":c.lastrowid,"status":"queued"}
            else:
                interval=x.get("interval_seconds")
                if isinstance(interval,bool) or not isinstance(interval,int) or not 1<=interval<=31536000: d.close(); return self.reply(400,{"error":"invalid_interval"})
                import time
                c=d.execute("INSERT INTO schedules(task,payload,interval,due) VALUES (?,?,?,?)",(task,json.dumps(payload),interval,time.time()+interval)); result={"schedule_id":c.lastrowid,"status":"scheduled"}
            d.commit(); d.close(); self.reply(202,result)
        except Exception: self.reply(400,{"error":"invalid_request"})
    def log_message(self,*a): pass
if not TOKEN or TOKEN=="replace-with-a-long-random-client-secret": raise RuntimeError("Set a unique CLIENT_API_TOKEN in .env")
if __name__=="__main__": dbopen().close(); ThreadingHTTPServer(("0.0.0.0",8080),API).serve_forever()
'''
    worker = r'''import sys
sys.dont_write_bytecode = True
import json, os, sqlite3, time
from tasks import handle
try:
 from workflow_runner import execute_workflow
except ImportError:
 execute_workflow=None
try:
 from authorization import execution_authorized
except ImportError:
 execution_authorized=lambda *args: False
DB=os.environ.get("CLIENT_DATABASE_PATH","/data/client.sqlite3")
CONTRACT=os.path.join(os.path.dirname(__file__),"task-contract.json")
AUTHORIZATION=os.path.join(os.path.dirname(__file__),"execution-authorization.json")
EXECUTION_KEY=os.environ.get("CLIENT_EXECUTION_AUTHORIZATION_KEY","")
CONTRACT_REQUIRED=False
def dbopen():
 return sqlite3.connect(DB,timeout=10)
def initialize():
 if CONTRACT_REQUIRED:
  if not os.path.isfile(CONTRACT):
   raise RuntimeError("Required client task contract is missing.")
  with open(CONTRACT,encoding="utf-8") as contract_file:
   contract=json.load(contract_file)
  if contract.get("workflow_approved") is not True or contract.get("contract_status")!="ready":
   raise RuntimeError("The client task contract is not approved and ready.")
 d=dbopen()
 d.execute("CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, task TEXT, payload TEXT, status TEXT DEFAULT 'queued', attempt_count INTEGER DEFAULT 0, result_json TEXT, error_message TEXT)")
 columns={row[1] for row in d.execute("PRAGMA table_info(jobs)")}
 if "attempt_count" not in columns:
  d.execute("ALTER TABLE jobs ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0")
 if "result_json" not in columns:
  d.execute("ALTER TABLE jobs ADD COLUMN result_json TEXT")
 if "error_message" not in columns:
  d.execute("ALTER TABLE jobs ADD COLUMN error_message TEXT")
 d.execute("UPDATE jobs SET status='queued' WHERE status='running'")
 d.commit(); d.close()
def run_once():
 d=dbopen()
 try:
  d.execute("BEGIN IMMEDIATE")
  row=d.execute("SELECT id,task,payload FROM jobs WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
  if row is None:
   d.rollback(); d.close(); return False
  jid,task,payload=row
  d.execute("UPDATE jobs SET status='running',attempt_count=COALESCE(attempt_count,0)+1 WHERE id=? AND status='queued'",(jid,))
  d.commit(); d.close()
 except Exception:
  d.rollback(); d.close(); raise
 try:
  task_payload=json.loads(payload)
  if CONTRACT_REQUIRED:
   if task!="__workflow__": raise ValueError("Contract-enabled runtimes accept only complete workflow jobs.")
   if execute_workflow is None: raise ValueError("This runtime package has no approved workflow runner.")
   with open(CONTRACT,encoding="utf-8") as contract_file: contract=json.load(contract_file)
   if not execution_authorized(CONTRACT,AUTHORIZATION,contract,EXECUTION_KEY):
    raise RuntimeError("Client task execution is disabled because the client-signed authorization is missing or invalid.")
   result=execute_workflow(contract,task_payload.get("step_payloads"),task_payload.get("approvals",{}))
  else:
   if task=="__workflow__": raise ValueError("Workflow jobs require an approved client task contract.")
   result=handle(task,task_payload)
  result_json=json.dumps(result,ensure_ascii=False,separators=(",",":"),allow_nan=False)
  status="completed"; error_message=None
 except Exception as exc:
  result_json=None; status="failed"
  error_message=f"{type(exc).__name__}: {exc}"[:1000]
  print(f"Job {jid} failed: {error_message}",flush=True)
 d=dbopen()
 d.execute("UPDATE jobs SET status=?,result_json=?,error_message=? WHERE id=? AND status='running'",(status,result_json,error_message,jid))
 d.commit(); d.close()
 return True
def run():
 initialize()
 while True:
  if not run_once(): time.sleep(2)
if __name__=="__main__": run()
'''
    workflow_runner = r'''"""Execute a complete approved client workflow in dependency order."""
from tasks import handle


class WorkflowExecutionError(RuntimeError):
    def __init__(self, step_id, message):
        self.step_id = step_id
        super().__init__(f"Workflow step {step_id} failed: {message}")


def _matches(value, schema):
    if not isinstance(schema, dict):
        return False
    kind = schema.get("type")
    if kind == "object":
        if not isinstance(value, dict):
            return False
        if any(key not in value for key in schema.get("required", [])):
            return False
        properties = schema.get("properties", {})
        extra = schema.get("additionalProperties", True)
        if extra is False and any(key not in properties for key in value):
            return False
        for key, item in value.items():
            if key in properties and not _matches(item, properties[key]):
                return False
            if key not in properties and isinstance(extra, dict) and not _matches(item, extra):
                return False
        return True
    if kind == "array":
        if not isinstance(value, list):
            return False
        item_schema = schema.get("items")
        return item_schema is None or all(_matches(item, item_schema) for item in value)
    if kind == "string":
        return isinstance(value, str) and len(value) >= schema.get("minLength", 0)
    return True


def execute_workflow(contract, step_payloads, approvals=None):
    """Execute only the exact steps in a ready, separately enabled contract."""
    if not isinstance(contract, dict) or contract.get("schema_version") != "1.0":
        raise ValueError("A supported client task contract is required.")
    if contract.get("workflow_approved") is not True or contract.get("contract_status") != "ready":
        raise PermissionError("The client workflow contract is not approved and ready.")
    if contract.get("unmapped_workflow_steps") != []:
        raise ValueError("The client workflow contract still contains unmapped steps.")
    if contract.get("execution_enabled") is not True:
        raise PermissionError("Client workflow execution is disabled pending separate authorization.")

    definitions = contract.get("task_definitions")
    if not isinstance(definitions, list) or not definitions:
        raise ValueError("The client workflow contract contains no task definitions.")
    if not isinstance(step_payloads, dict):
        raise ValueError("Workflow step_payloads must be an object.")
    if approvals is None:
        approvals = {}
    elif not isinstance(approvals, dict):
        raise ValueError("Workflow approvals must be an object.")

    step_ids = []
    required_approvals = set()
    for definition in definitions:
        if not isinstance(definition, dict):
            raise ValueError("The client workflow contract contains an invalid step.")
        step_id = definition.get("step_id")
        if not isinstance(step_id, str) or not step_id or step_id in step_ids:
            raise ValueError("The client workflow contract contains a missing or duplicate step id.")
        dependencies = definition.get("depends_on", [])
        if not isinstance(dependencies, list) or any(item not in step_ids for item in dependencies):
            raise ValueError(f"Workflow step {step_id} has an invalid dependency order.")
        if definition.get("requires_human_approval") is True:
            required_approvals.add(step_id)
        step_ids.append(step_id)

    if set(step_payloads) != set(step_ids):
        raise ValueError("Workflow payloads must be supplied for every declared step and no others.")
    if set(approvals) - required_approvals:
        raise ValueError("Workflow approvals contain an undeclared approval step.")
    for step_id in required_approvals:
        record = approvals.get(step_id)
        if (
            not isinstance(record, dict)
            or not isinstance(record.get("approved_by"), str)
            or not record["approved_by"].strip()
            or not isinstance(record.get("approval_reference"), str)
            or not record["approval_reference"].strip()
        ):
            raise PermissionError(f"Workflow step {step_id} requires recorded human approval.")

    results = {}
    for definition in definitions:
        step_id = definition["step_id"]
        task_name = definition.get("task_name")
        dependencies = definition.get("depends_on", [])
        if any(dependency not in results for dependency in dependencies):
            raise ValueError(f"Workflow step {step_id} cannot run before its dependencies.")
        payload = step_payloads[step_id]
        if not _matches(payload, definition.get("payload_schema", {})):
            raise ValueError(f"Workflow step {step_id} payload does not match its contract schema.")
        try:
            results[step_id] = handle(task_name, payload)
        except Exception as exc:
            raise WorkflowExecutionError(step_id, f"{type(exc).__name__}: {exc}") from exc

    return {"workflow_status": "completed", "step_results": results}
'''
    scheduler = r'''import os, sqlite3, time
DB=os.environ.get("CLIENT_DATABASE_PATH","/data/client.sqlite3")
while True:
 now=time.time(); d=sqlite3.connect(DB,timeout=10)
 due=d.execute("SELECT id,task,payload,interval FROM schedules WHERE enabled=1 AND due<=?",(now,)).fetchall()
 for sid,task,payload,interval in due:
  d.execute("INSERT INTO jobs(task,payload) VALUES (?,?)",(task,payload))
  d.execute("UPDATE schedules SET due=? WHERE id=?",(now+interval,sid))
 d.commit(); d.close(); time.sleep(2)
'''
    compose = """services:
  api:
    build: .
    env_file: .env
    ports: ["127.0.0.1:8080:8080"]
    volumes: [client_data:/data, backup_data:/backups]
    restart: unless-stopped
    healthcheck:
      test: ["CMD","python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health',timeout=3)"]
      interval: 30s
      timeout: 5s
      retries: 3
  worker:
    build: .
    command: ["python","worker.py"]
    env_file: .env
    volumes: [client_data:/data]
    depends_on:
      api:
        condition: service_healthy
    restart: unless-stopped
"""
    if scheduled: compose += """  scheduler:
    build: .
    command: ["python","scheduler.py"]
    env_file: .env
    volumes: [client_data:/data]
    depends_on:
      api:
        condition: service_healthy
    restart: unless-stopped
"""
    compose += "volumes:\n  client_data:\n  backup_data:\n"
    if validated_contract is not None:
      app = app.replace("CONTRACT_REQUIRED=False", "CONTRACT_REQUIRED=True")
      worker = worker.replace("CONTRACT_REQUIRED=False", "CONTRACT_REQUIRED=True")
      allowed = sorted({item["task_name"] for item in validated_contract["task_definitions"]})
      tasks = tasks.replace(
        'ALLOWED_TASKS = frozenset({"validate_required_fields", "count_records", "filter_records", "map_fields", "render_template"})',
        "ALLOWED_TASKS = frozenset(" + repr(tuple(allowed)) + ")",
      )
    deployment_validator = r'''"""Client-side acceptance checks for an independently deployed runtime."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request


def _request(base_url, path, token=None):
    headers = {}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(base_url.rstrip("/") + path, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
        except Exception:
            body = {}
        return exc.code, body


def _token_from_environment():
    token = os.environ.get("CLIENT_API_TOKEN", "")
    if token:
        return token
    env_file = Path(".env")
    if env_file.is_file() and not env_file.is_symlink():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("CLIENT_API_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": str(detail)[:300]}


def main():
    parser = argparse.ArgumentParser(
        description="Validate a client-owned runtime independently of Auto Engine."
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument(
        "--confirm-auto-engine-disconnected",
        action="store_true",
        help="Confirm Auto Engine has been shut down/disconnected for this project.",
    )
    parser.add_argument(
        "--restart-services",
        action="store_true",
        help="Restart client runtime services to test recovery and persistent storage.",
    )
    parser.add_argument("--evidence", default="deployment-validation.json")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    manifest_path = root / "manifest.json"
    checks = []
    if not args.confirm_auto_engine_disconnected:
        raise SystemExit(
            "Run this acceptance test only after Auto Engine is disconnected; "
            "pass --confirm-auto-engine-disconnected to record that operator confirmation."
        )
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if (
            manifest.get("package_status") != "generated_scaffold"
            or manifest.get("auto_engine_runtime_dependency") is not False
        ):
            raise ValueError("Runtime manifest does not describe an independent client package.")
        checks.append(_check("project_identity", True, manifest.get("project_code", "")))
    except Exception as exc:
        checks.append(_check("project_identity", False, type(exc).__name__))
        manifest = {}

    token = _token_from_environment()
    checks.append(_check("client_api_secret", bool(token) and len(token) >= 32, "Secret present; value not recorded."))

    try:
        config = subprocess.run(
            ["docker", "compose", "config", "--quiet"],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        checks.append(_check("compose_configuration", config.returncode == 0, config.stderr or "Docker Compose configuration valid."))
    except Exception as exc:
        checks.append(_check("compose_configuration", False, type(exc).__name__))

    try:
        running = subprocess.run(
            ["docker", "compose", "ps", "--services", "--filter", "status=running"],
            cwd=root, capture_output=True, text=True, timeout=30,
        )
        services = set(running.stdout.splitlines()) if running.returncode == 0 else set()
        required = set(manifest.get("required_services", ["api", "worker"]))
        missing = sorted(required - services)
        checks.append(_check("runtime_services", running.returncode == 0 and not missing, "Missing services: " + ", ".join(missing) if missing else "Required client services are running."))
    except Exception as exc:
        checks.append(_check("runtime_services", False, type(exc).__name__))

    try:
        status, body = _request(args.base_url, "/health")
        checks.append(_check("api_health", status == 200 and body.get("status") == "healthy", "HTTP " + str(status)))
    except Exception as exc:
        checks.append(_check("api_health", False, type(exc).__name__))

    try:
        unauth_status, _ = _request(args.base_url, "/jobs/2147483647")
        auth_status, auth_body = _request(args.base_url, "/jobs/2147483647", token)
        checks.append(_check(
            "api_authentication",
            unauth_status == 401 and auth_status == 404 and auth_body.get("error") == "job_not_found",
            "Unauthenticated request rejected and authenticated lookup reached the job store."
        ))
    except Exception as exc:
        checks.append(_check("api_authentication", False, type(exc).__name__))

    if args.restart_services:
        try:
            restart = subprocess.run(
                ["docker", "compose", "restart"],
                cwd=root, capture_output=True, text=True, timeout=90,
            )
            checks.append(_check("runtime_restart", restart.returncode == 0, restart.stderr or "Client services restarted."))
            healthy = False
            for _ in range(20):
                try:
                    status, body = _request(args.base_url, "/health")
                    healthy = status == 200 and body.get("status") == "healthy"
                except Exception:
                    healthy = False
                if healthy:
                    break
                time.sleep(2)
            checks.append(_check("health_after_restart", healthy, "Client API recovered after restart." if healthy else "Client API did not recover within 40 seconds."))
        except Exception as exc:
            checks.append(_check("runtime_restart", False, type(exc).__name__))
            checks.append(_check("health_after_restart", False, "Restart was not completed."))

    passed = all(item["passed"] for item in checks)
    evidence = {
        "schema_version": "1.0",
        "project_id": manifest.get("project_id"),
        "project_code": manifest.get("project_code"),
        "status": "DEPLOYMENT_VALIDATED" if passed else "DEPLOYMENT_NOT_VALIDATED",
        "verified": passed,
        "auto_engine_disconnected": {
            "operator_confirmed": True,
            "confirmation_flag": "--confirm-auto-engine-disconnected",
        },
        "checks": checks,
        "validation_reference": "DEPLOY-" + str(manifest.get("project_code", "UNKNOWN")) + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") if passed else None,
        "validated_at": datetime.now(timezone.utc).isoformat() if passed else None,
        "limitations": [
            "Auto Engine disconnection is an operator confirmation, not a remote process inspection.",
            "This acceptance test validates the runtime scaffold and API boundary; it does not certify client-specific business logic, external integrations, TLS, backups, or production readiness.",
        ],
    }
    Path(args.evidence).write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": evidence["status"],
        "project_code": evidence["project_code"],
        "passed_checks": sum(1 for item in checks if item["passed"]),
        "total_checks": len(checks),
        "evidence_file": args.evidence,
        "validation_reference": evidence["validation_reference"],
    }, ensure_ascii=False))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
'''

    operation_validator = r'''"""Prove client workflow execution and persistence after Auto Engine disconnect."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request


def _request(base_url, path, token, payload=None):
    data = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=data,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
        },
        method="GET" if data is None else "POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
        except Exception:
            body = {}
        return exc.code, body


def _token():
    value = os.environ.get("CLIENT_API_TOKEN", "")
    if value:
        return value
    env_path = Path(".env")
    if env_path.is_file() and not env_path.is_symlink():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("CLIENT_API_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""


def _check(name, passed, detail):
    return {"name": name, "passed": bool(passed), "detail": str(detail)[:300]}


def main():
    parser = argparse.ArgumentParser(
        description="Run a client-owned workflow and verify its result survives a runtime restart."
    )
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--confirm-auto-engine-disconnected", action="store_true")
    parser.add_argument("--restart-services", action="store_true")
    parser.add_argument("--workflow-input", help="JSON file with step_payloads and optional real human approvals.")
    parser.add_argument("--timeout-seconds", type=int, default=90)
    parser.add_argument("--evidence", required=True, help="Evidence output path outside this runtime package.")
    args = parser.parse_args()

    if not args.confirm_auto_engine_disconnected:
        raise SystemExit("Confirm Auto Engine is shut down/disconnected before testing.")
    if not args.restart_services:
        raise SystemExit("The full independence test requires --restart-services to verify persistence after restart.")
    if isinstance(args.timeout_seconds, bool) or not 5 <= args.timeout_seconds <= 600:
        raise SystemExit("--timeout-seconds must be between 5 and 600.")

    root = Path(__file__).resolve().parent
    evidence_path = Path(args.evidence).expanduser().resolve()
    if evidence_path == root or root in evidence_path.parents:
        raise SystemExit("Evidence must be written outside the runtime package so it cannot alter signed package integrity.")
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("package_status") != "generated_scaffold" or manifest.get("auto_engine_runtime_dependency") is not False:
        raise SystemExit("This is not an independent client runtime package.")
    token = _token()
    checks = [
        _check("auto_engine_disconnected", True, "Operator confirmed Auto Engine is shut down/disconnected."),
        _check("client_api_secret", bool(token) and len(token) >= 32, "Client API secret present; value not recorded."),
    ]
    if not checks[-1]["passed"]:
        raise SystemExit("Set a valid CLIENT_API_TOKEN in the client runtime .env file.")

    contract_path = root / "task-contract.json"
    if contract_path.is_file():
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        if (
            manifest.get("task_contract_execution_enabled") is not True
            or contract.get("execution_enabled") is not True
            or contract.get("contract_status") != "ready"
        ):
            raise SystemExit("The client workflow is not enabled by a valid client execution authorization.")
        if not args.workflow_input:
            raise SystemExit("--workflow-input is required for an authorized workflow runtime.")
        input_path = Path(args.workflow_input).expanduser().resolve()
        if input_path.is_relative_to(root):
            raise SystemExit("Workflow test input must be stored outside the runtime package.")
        workflow_input = json.loads(input_path.read_text(encoding="utf-8"))
        if not isinstance(workflow_input, dict) or not isinstance(workflow_input.get("step_payloads"), dict):
            raise SystemExit("Workflow input must contain a step_payloads object.")
        payload = {
            "step_payloads": workflow_input["step_payloads"],
            "approvals": workflow_input.get("approvals", {}),
        }
        endpoint = "/workflows"
        expected_workflow = True
    else:
        if args.workflow_input:
            raise SystemExit("A generic runtime without a task contract does not accept workflow input.")
        payload = {"task_name": "count_records", "payload": {"records": [1, 2, 3]}}
        endpoint = "/jobs"
        expected_workflow = False

    try:
        status, submitted = _request(args.base_url, endpoint, token, payload)
        job_id = submitted.get("job_id") if isinstance(submitted, dict) else None
        checks.append(_check("client_job_submission", status == 202 and isinstance(job_id, int), "HTTP " + str(status)))
    except Exception as exc:
        checks.append(_check("client_job_submission", False, type(exc).__name__))
        job_id = None

    result = None
    if job_id is not None:
        deadline = time.monotonic() + args.timeout_seconds
        while time.monotonic() < deadline:
            try:
                read_status, job = _request(args.base_url, "/jobs/" + str(job_id), token)
                if read_status == 200 and isinstance(job, dict):
                    if job.get("status") in ("completed", "failed"):
                        result = job
                        break
            except Exception:
                pass
            time.sleep(2)
    completed = isinstance(result, dict) and result.get("status") == "completed"
    result_value = result.get("result") if isinstance(result, dict) else None
    result_valid = (
        isinstance(result_value, dict)
        and result_value.get("workflow_status") == "completed"
        and isinstance(result_value.get("step_results"), dict)
    ) if expected_workflow else (
        isinstance(result_value, dict) and result_value.get("count") == 3
    )
    checks.append(_check("client_job_completed", completed, "Job " + str(job_id) + (" completed." if completed else " did not complete successfully.")))
    checks.append(_check("client_operation_result", result_valid, "Returned result matches the expected operation." if result_valid else "Returned result did not match the expected operation."))

    restart_ok = False
    try:
        restart = subprocess.run(
            ["docker", "compose", "restart"],
            cwd=root, capture_output=True, text=True, timeout=90,
        )
        restart_ok = restart.returncode == 0
        checks.append(_check("client_runtime_restart", restart_ok, restart.stderr or "Client-owned API/worker services restarted."))
    except Exception as exc:
        checks.append(_check("client_runtime_restart", False, type(exc).__name__))

    persisted = False
    if restart_ok and job_id is not None:
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            try:
                read_status, after = _request(args.base_url, "/jobs/" + str(job_id), token)
                if read_status == 200 and isinstance(after, dict):
                    persisted = (
                        after.get("status") == "completed"
                        and after.get("result") == result_value
                    )
                    break
            except Exception:
                pass
            time.sleep(2)
    checks.append(_check("result_persisted_after_restart", persisted, "The completed job and exact result remained available after restart." if persisted else "The completed job result was not verified after restart."))

    passed = all(item["passed"] for item in checks)
    evidence = {
        "schema_version": "1.0",
        "project_id": manifest.get("project_id"),
        "project_code": manifest.get("project_code"),
        "status": "INDEPENDENT_OPERATION_VERIFIED" if passed else "INDEPENDENT_OPERATION_NOT_VERIFIED",
        "verified": passed,
        "auto_engine_disconnected": {"operator_confirmed": True},
        "job_id": job_id,
        "checks": checks,
        "verified_at": datetime.now(timezone.utc).isoformat() if passed else None,
        "limitations": [
            "Auto Engine disconnection is an operator attestation, not a remote process inspection.",
            "This verifies the tested client workflow/runtime path and persisted result, not every business case, external integration, security control, backup, or production-readiness requirement.",
        ],
    }
    evidence_path.parent.mkdir(parents=True, exist_ok=True)
    evidence_path.write_text(
        json.dumps(evidence, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps({
        "status": evidence["status"],
        "project_code": evidence["project_code"],
        "job_id": job_id,
        "passed_checks": sum(1 for item in checks if item["passed"]),
        "total_checks": len(checks),
        "evidence_file": str(evidence_path),
    }, ensure_ascii=False))
    raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
'''

    deployment_runner = r'''import sys
sys.dont_write_bytecode = True
"""Deploy a standalone runtime to a client-owned Docker host."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import time
import urllib.request


def _environment(root):
    values = dict(os.environ)
    env_file = root / ".env"
    if env_file.is_symlink() or not env_file.is_file():
        raise SystemExit("Create a regular .env file from .env.example before deployment.")
    for line in env_file.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        name, value = stripped.split("=", 1)
        values.setdefault(name.strip(), value.strip().strip('"').strip("'"))
    token = values.get("CLIENT_API_TOKEN", "")
    if len(token) < 32 or token.lower().startswith("replace-with"):
        raise SystemExit("Set a unique random CLIENT_API_TOKEN of at least 32 characters in .env.")
    return values


def _run(command, root, timeout=90):
    result = subprocess.run(
        command, cwd=root, capture_output=True, text=True, timeout=timeout
    )
    if result.returncode != 0:
        raise SystemExit(
            "Command failed: " + " ".join(command[:3]) +
            " (exit " + str(result.returncode) + "). Review Docker output locally."
        )
    return result


def _verify_execution_authorization(root, manifest, values):
    contract_path = root / "task-contract.json"
    if not contract_path.is_file():
        return
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    if manifest.get("task_contract_execution_enabled") is not True:
        if contract.get("execution_enabled") is True:
            raise SystemExit("Task contract and runtime manifest execution flags disagree.")
        return
    key = values.get("CLIENT_EXECUTION_AUTHORIZATION_KEY", "")
    if len(key) < 32 or key.lower().startswith("replace-with"):
        raise SystemExit("A valid client execution authorization key is required for an enabled workflow.")
    spec = importlib.util.spec_from_file_location("client_runtime_authorization", root / "authorization.py")
    if spec is None or spec.loader is None:
        raise SystemExit("The runtime authorization verifier is missing.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    if not module.execution_authorized(
        contract_path,
        root / "execution-authorization.json",
        contract,
        key,
    ):
        raise SystemExit("Client execution authorization or deployment evidence is invalid.")


def _healthy(base_url):
    try:
        request = urllib.request.Request(base_url.rstrip("/") + "/health")
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status == 200 and json.loads(response.read().decode("utf-8")).get("status") == "healthy"
    except Exception:
        return False


def main():
    parser = argparse.ArgumentParser(
        description="Deploy the generated runtime to a client-owned Docker host."
    )
    parser.add_argument("--deploy", action="store_true", help="Build and start the client-owned services.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--timeout-seconds", type=int, default=120)
    args = parser.parse_args()
    if not 10 <= args.timeout_seconds <= 900:
        raise SystemExit("--timeout-seconds must be between 10 and 900.")

    root = Path(__file__).resolve().parent
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SystemExit("A valid runtime manifest is required.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if (
        manifest.get("package_status") != "generated_scaffold"
        or manifest.get("auto_engine_runtime_dependency") is not False
    ):
        raise SystemExit("This is not an independent client runtime package.")
    values = _environment(root)
    _verify_execution_authorization(root, manifest, values)
    _run(["docker", "compose", "config", "--quiet"], root, timeout=30)

    if not args.deploy:
        print(json.dumps({
            "status": "CONFIGURATION_READY",
            "project_code": manifest.get("project_code"),
            "deployment_started": False,
            "message": "Docker Compose configuration and client secrets passed preflight. Re-run with --deploy to start services.",
        }, ensure_ascii=False))
        return

    _run(["docker", "compose", "up", "--build", "-d"], root, timeout=600)
    deadline = time.monotonic() + args.timeout_seconds
    healthy = False
    while time.monotonic() < deadline:
        if _healthy(args.base_url):
            healthy = True
            break
        time.sleep(3)
    if not healthy:
        raise SystemExit("Client API did not become healthy before the deployment timeout.")

    running = _run(
        ["docker", "compose", "ps", "--services", "--filter", "status=running"],
        root,
        timeout=30,
    )
    services = set(running.stdout.splitlines())
    required = set(manifest.get("required_services", ["api", "worker"]))
    missing = sorted(required - services)
    if missing:
        raise SystemExit("Required client services are not running: " + ", ".join(missing))
    print(json.dumps({
        "status": "DEPLOYED_HEALTHY",
        "project_code": manifest.get("project_code"),
        "deployment_started": True,
        "running_services": sorted(services),
        "api_health": "healthy",
        "execution_authorized": manifest.get("task_contract_execution_enabled") is True,
        "message": "Client-owned runtime deployed. Run validate_deployment.py next to produce deployment evidence.",
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
'''

    backup_runner = "\"\"\"Safe offline backup and restore for the client runtime SQLite database.\"\"\"\nimport argparse\nfrom datetime import datetime, timezone\nimport hashlib\nimport json\nimport os\nfrom pathlib import Path\nimport sqlite3\nimport tempfile\n\n\ndef _identity(root):\n    manifest_path = root / \"manifest.json\"\n    if manifest_path.is_symlink() or not manifest_path.is_file():\n        raise SystemExit(\"A regular runtime manifest is required.\")\n    manifest = json.loads(manifest_path.read_text(encoding=\"utf-8\"))\n    project_id = manifest.get(\"project_id\")\n    project_code = manifest.get(\"project_code\")\n    if not isinstance(project_id, str) or not project_id.strip():\n        raise SystemExit(\"Runtime project identity is invalid.\")\n    if not isinstance(project_code, str) or not project_code.strip():\n        raise SystemExit(\"Runtime permanent project code is required.\")\n    if manifest.get(\"auto_engine_runtime_dependency\") is not False:\n        raise SystemExit(\"This is not an independent client runtime.\")\n    return project_id, project_code\n\n\ndef _regular_database(path, must_exist=True):\n    path = Path(path).expanduser()\n    if path.is_symlink():\n        raise SystemExit(\"Database paths cannot be symbolic links.\")\n    if must_exist and (not path.exists() or not path.is_file()):\n        raise SystemExit(\"The SQLite database file does not exist.\")\n    if path.exists() and not path.is_file():\n        raise SystemExit(\"The SQLite database path must be a regular file.\")\n    return path.resolve()\n\n\ndef _integrity(path):\n    with sqlite3.connect(\"file:\" + str(path) + \"?mode=ro\", uri=True, timeout=10) as db:\n        rows = db.execute(\"PRAGMA integrity_check\").fetchall()\n    return len(rows) == 1 and rows[0][0] == \"ok\"\n\n\ndef _sha256(path):\n    digest = hashlib.sha256()\n    with Path(path).open(\"rb\") as stream:\n        for chunk in iter(lambda: stream.read(1024 * 1024), b\"\"):\n            digest.update(chunk)\n    return digest.hexdigest()\n\n\ndef _online_copy(source, destination):\n    source_db = sqlite3.connect(str(source), timeout=30)\n    target_db = sqlite3.connect(str(destination), timeout=30)\n    try:\n        source_db.backup(target_db, pages=256, sleep=0.05)\n        target_db.commit()\n    finally:\n        target_db.close()\n        source_db.close()\n\n\ndef _atomic_backup(source, destination):\n    destination.parent.mkdir(parents=True, exist_ok=True)\n    if destination.exists() or destination.is_symlink():\n        raise SystemExit(\"Refusing to overwrite an existing backup.\")\n    fd, temporary_name = tempfile.mkstemp(prefix=\".backup-\", suffix=\".sqlite3\", dir=destination.parent)\n    os.close(fd)\n    temporary = Path(temporary_name)\n    try:\n        _online_copy(source, temporary)\n        if not _integrity(temporary):\n            raise SystemExit(\"The generated backup failed SQLite integrity_check.\")\n        with temporary.open(\"rb\") as stream:\n            os.fsync(stream.fileno())\n        os.replace(temporary, destination)\n    finally:\n        if temporary.exists():\n            temporary.unlink()\n\n\ndef _write_metadata(database, project_id, project_code, purpose):\n    metadata = {\n        \"schema_version\": \"1.0\",\n        \"project_id\": project_id,\n        \"project_code\": project_code,\n        \"database_file\": database.name,\n        \"sha256\": _sha256(database),\n        \"integrity_check\": \"ok\",\n        \"purpose\": purpose,\n        \"created_at\": datetime.now(timezone.utc).isoformat(),\n    }\n    metadata_path = database.with_suffix(database.suffix + \".json\")\n    temporary = metadata_path.with_name(\".\" + metadata_path.name + \".tmp\")\n    temporary.write_text(json.dumps(metadata, indent=2, sort_keys=True) + \"\\n\", encoding=\"utf-8\")\n    os.replace(temporary, metadata_path)\n    return metadata_path\n\n\ndef create_backup(source, backup_dir, project_id, project_code, purpose=\"scheduled_or_manual\"):\n    source = _regular_database(source)\n    if not _integrity(source):\n        raise SystemExit(\"Source database failed SQLite integrity_check; refusing backup.\")\n    folder = Path(backup_dir).expanduser()\n    if folder.is_symlink():\n        raise SystemExit(\"Backup directory cannot be a symbolic link.\")\n    folder.mkdir(parents=True, exist_ok=True)\n    folder = folder.resolve()\n    stamp = datetime.now(timezone.utc).strftime(\"%Y%m%dT%H%M%SZ\")\n    destination = folder / (project_code + \"-\" + stamp + \".sqlite3\")\n    counter = 1\n    while destination.exists() or destination.is_symlink():\n        destination = folder / (project_code + \"-\" + stamp + \"-\" + str(counter) + \".sqlite3\")\n        counter += 1\n    _atomic_backup(source, destination)\n    metadata = _write_metadata(destination, project_id, project_code, purpose)\n    return destination, metadata\n\n\ndef restore_backup(backup, destination, backup_dir, project_id, project_code):\n    backup = _regular_database(backup)\n    metadata_path = backup.with_suffix(backup.suffix + \".json\")\n    if metadata_path.is_symlink() or not metadata_path.is_file():\n        raise SystemExit(\"A matching backup metadata file is required.\")\n    metadata = json.loads(metadata_path.read_text(encoding=\"utf-8\"))\n    if (\n        metadata.get(\"schema_version\") != \"1.0\"\n        or metadata.get(\"project_id\") != project_id\n        or metadata.get(\"project_code\") != project_code\n        or metadata.get(\"database_file\") != backup.name\n        or metadata.get(\"integrity_check\") != \"ok\"\n        or metadata.get(\"sha256\") != _sha256(backup)\n        or not _integrity(backup)\n    ):\n        raise SystemExit(\"Backup integrity or project identity verification failed.\")\n    destination = _regular_database(destination, must_exist=False)\n    destination.parent.mkdir(parents=True, exist_ok=True)\n    pre_restore = None\n    if destination.exists():\n        pre_restore, _ = create_backup(\n            destination, backup_dir, project_id, project_code, purpose=\"pre_restore_safety_copy\"\n        )\n    fd, temporary_name = tempfile.mkstemp(prefix=\".restore-\", suffix=\".sqlite3\", dir=destination.parent)\n    os.close(fd)\n    temporary = Path(temporary_name)\n    try:\n        _online_copy(backup, temporary)\n        if not _integrity(temporary):\n            raise SystemExit(\"Restored staging database failed SQLite integrity_check.\")\n        with temporary.open(\"rb\") as stream:\n            os.fsync(stream.fileno())\n        os.replace(temporary, destination)\n    finally:\n        if temporary.exists():\n            temporary.unlink()\n    return pre_restore\n\n\ndef main():\n    parser = argparse.ArgumentParser(\n        description=\"Back up or restore the client-owned SQLite database. Stop client services before restore.\"\n    )\n    parser.add_argument(\"--database\", default=os.environ.get(\"CLIENT_DATABASE_PATH\", \"/data/client.sqlite3\"))\n    parser.add_argument(\"--backup-dir\", default=\"../client-runtime-backups\")\n    parser.add_argument(\"--backup\", action=\"store_true\")\n    parser.add_argument(\"--restore\", metavar=\"BACKUP_FILE\")\n    parser.add_argument(\"--confirm-services-stopped\", action=\"store_true\")\n    args = parser.parse_args()\n    if args.backup == bool(args.restore):\n        raise SystemExit(\"Choose exactly one of --backup or --restore.\")\n    root = Path(__file__).resolve().parent\n    project_id, project_code = _identity(root)\n    if args.backup:\n        database, metadata = create_backup(\n            args.database, args.backup_dir, project_id, project_code\n        )\n        print(json.dumps({\n            \"status\": \"BACKUP_VERIFIED\",\n            \"project_code\": project_code,\n            \"backup_file\": str(database),\n            \"metadata_file\": str(metadata),\n            \"sha256\": _sha256(database),\n        }, indent=2))\n        return\n    if not args.confirm_services_stopped:\n        raise SystemExit(\"Restore requires --confirm-services-stopped after stopping API, worker and scheduler services.\")\n    pre_restore = restore_backup(\n        args.restore, args.database, args.backup_dir, project_id, project_code\n    )\n    print(json.dumps({\n        \"status\": \"RESTORE_VERIFIED\",\n        \"project_code\": project_code,\n        \"database_file\": str(Path(args.database).expanduser()),\n        \"pre_restore_backup\": str(pre_restore) if pre_restore else None,\n        \"message\": \"SQLite integrity and project-bound backup metadata verified.\",\n    }, indent=2))\n\n\nif __name__ == \"__main__\":\n    main()\n"

    files = {
      "app.py":app,"worker.py":worker,"tasks.py":tasks,
      "validate_deployment.py":deployment_validator,
      "verify_independent_operation.py":operation_validator,
      "deploy_client_runtime.py":deployment_runner,
      "backup_client_runtime.py":backup_runner,
      "requirements.txt":"",
      ".env.example":"CLIENT_API_TOKEN=replace-with-a-long-random-client-secret\nCLIENT_EXECUTION_AUTHORIZATION_KEY=replace-with-at-least-32-random-characters\nCLIENT_DATABASE_PATH=/data/client.sqlite3\n",
      ".dockerignore":".env\n.git\n__pycache__\n*.pyc\n",
      "Dockerfile":"FROM python:3.12-slim\nENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1\nWORKDIR /app\nCOPY . .\nRUN useradd --system --uid 10001 clientapp && mkdir -p /data /backups && chown -R clientapp:clientapp /app /data /backups\nUSER clientapp\nEXPOSE 8080\nCMD [\"python\",\"app.py\"]\n",
      "docker-compose.yml":compose,
      "README.md":f"""# Client runtime {namespace}

Independent client-owned runtime scaffold. It has its own API, persistent SQLite
volume, background worker, and {"recurring scheduler" if scheduled else "no scheduler"}.
It does not import or require Auto Engine.

This is NOT a finished client product. The runtime includes a small allowlisted
set of generic data utility tasks and only those provider adapters explicitly
included in the project integration list. Other client-specific business logic
and provider integrations still require implementation. Unsupported jobs are marked
failed, never reported as successful. Authenticated GET /jobs/{id} returns job
status, result, and bounded error details.

Copy .env.example to .env and set a unique long random CLIENT_API_TOKEN.
Never reuse Auto Engine credentials or commit .env. Install Docker Engine and the
Docker Compose plugin on a server controlled by the client. Run
`python deploy_client_runtime.py` for preflight, then
`python deploy_client_runtime.py --deploy` to build and start the services.
This deploys to the existing client-owned Docker host; it does not provision a
cloud account, VPS, DNS, TLS certificate, or external hosting service.
The API binds to localhost. Public exposure requires TLS, reviewed authentication
and authorization, rate limiting, monitoring, backups and tested restores.

{"Execution starts disabled. After the client approves the workflow and the client-side deployment acceptance test reports DEPLOYMENT_VALIDATED, note its printed validation_reference. Put a separate random CLIENT_EXECUTION_AUTHORIZATION_KEY (at least 32 characters) in .env and run authorize_execution.py in this package directory with --approved-by, --approval-reference, and --deployment-validation-reference set to that exact reference. The command checks the project-bound evidence file and required passing checks, signs its SHA-256 together with the task contract and runtime package, and updates the integrity manifest. The Auto Engine disconnection flag in that evidence is operator-confirmed, not remotely proven. Rebuild/restart the runtime with docker compose up --build -d to apply authorization." if validated_contract else "No workflow execution contract is included in this generic runtime scaffold."}

Database backup: run `docker compose exec api python backup_client_runtime.py --backup` to create a consistent SQLite online backup and a project-bound SHA-256 metadata file in the persistent `backup_data` volume. Copy verified backup files off the host using the client's approved secure transfer process; the volume alone is not an off-site backup. Backups may contain client job payloads and results; restrict filesystem access and use encrypted off-host storage according to the client data policy. No encryption or off-site transfer is provided by this utility. For restore, stop API, worker and scheduler services first, then run the one-off API service with `docker compose run --rm --no-deps api python backup_client_runtime.py --restore /backups/FILE.sqlite3 --confirm-services-stopped` (replace FILE with the actual backup filename). The utility verifies project identity, hash and SQLite integrity, creates a pre-restore safety backup when a database already exists, and atomically replaces the database. Perform a restore drill before relying on backups.

No hosting has been provisioned. After deployment, run
`python validate_deployment.py --confirm-auto-engine-disconnected` from this
directory on the client-owned host. Add `--restart-services` to include a
runtime restart/recovery check. The script checks the Compose configuration,
required running services, API health, authentication boundary and (optionally)
health recovery after restart, then writes a deployment evidence JSON file.
The disconnection flag records an operator confirmation; it cannot remotely
prove that Auto Engine is stopped. After authorization, run
`python verify_independent_operation.py --confirm-auto-engine-disconnected --restart-services --evidence ../independent-operation-evidence.json`
from this directory. For a workflow-enabled package, also supply
`--workflow-input /path/outside/package/workflow-test-input.json` containing
real step payloads and any actual required human approvals. This second test
submits a client job, waits for its result, restarts the client runtime, and
checks that the same completed result is still available. Keep its evidence
outside the runtime package so signed package integrity is preserved. A
successful scaffold check is not a production-readiness certification.
"""
    }
    if scheduled: files["scheduler.py"]=scheduler
    if validated_contract is not None:
      files["task-contract.json"] = json.dumps(validated_contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
      files["workflow_runner.py"] = workflow_runner
      files["authorization.py"] = authorization
      files["authorize_execution.py"] = authorize_execution
    apply_client_runtime_health(files)
    apply_client_runtime_resilience(files)
    apply_client_runtime_idempotency(files)
    apply_client_runtime_backup_policy(files)
    apply_client_runtime_lifecycle(files)
    apply_client_runtime_integrations(files, manifest.get("integrations", []))
    apply_client_runtime_twilio(files, manifest.get("integrations", []))
    apply_client_runtime_postgres(files, manifest.get("integrations", []))
    apply_client_runtime_email(files, manifest.get("integrations", []))
    return {"schema_version":"1.0","project_id":manifest.get("project_id"),
      "project_code":manifest.get("project_code"),"project_namespace":namespace,
      "package_status":"generated_scaffold","production_ready":False,
      "auto_engine_runtime_dependency":False,
      "task_contract_status":validated_contract["contract_status"] if validated_contract else None,
      "task_contract_execution_enabled":False if validated_contract else None,
      "required_services":["api","worker","backup"] + (["scheduler"] if scheduled else []),
      "files":files,
      "limitations":["Only allowlisted generic data utility tasks and explicitly configured provider adapters are implemented; other client-specific business logic and integrations still require implementation.","No hosting resources provisioned.","Authentication, TLS and monitoring require review; restore must be tested on the client host.","Independent deployment and acceptance tests have not run."]}


_RUNTIME_FILENAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*\Z")
_SHA256 = re.compile(r"[a-f0-9]{64}\Z")
_HIDDEN_RUNTIME_FILES = {".env.example", ".dockerignore"}


def _safe_runtime_filename(name: Any) -> bool:
    return (
        isinstance(name, str)
        and name not in ("", ".", "..", "manifest.json")
        and "/" not in name
        and "\\" not in name
        and (
            name in _HIDDEN_RUNTIME_FILES
            or (not name.startswith(".") and bool(_RUNTIME_FILENAME.fullmatch(name)))
        )
    )


def verify_client_runtime_package(directory: str | Path) -> dict[str, Any]:
    """Verify every exported runtime file against its package manifest."""
    root = Path(directory).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Client runtime package path must be a real directory.")
    root = root.resolve()
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Client runtime package manifest is missing or unsafe.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Client runtime package manifest is not valid UTF-8 JSON.") from exc
    if not isinstance(manifest, dict) or manifest.get("schema_version") != "1.0":
        raise ValueError("Unsupported client runtime package manifest.")
    if manifest.get("package_status") != "generated_scaffold":
        raise ValueError("Client runtime package status is invalid.")
    project_id = manifest.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("Client runtime package project_id is invalid.")
    project_code = manifest.get("project_code")
    if project_code is not None and (
        not isinstance(project_code, str) or not PROJECT_CODE_PATTERN.fullmatch(project_code)
    ):
        raise ValueError("Client runtime package permanent project_code is invalid.")
    execution_enabled = manifest.get("task_contract_execution_enabled")
    if execution_enabled not in (None, False, True):
        raise ValueError("Client runtime package execution flag is invalid.")
    entries = manifest.get("files")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Client runtime package manifest contains no files.")
    expected = {"manifest.json"}
    verified = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Client runtime package contains an invalid file entry.")
        filename = entry.get("filename")
        size = entry.get("size_bytes")
        digest = entry.get("sha256")
        if not _safe_runtime_filename(filename):
            raise ValueError("Client runtime package contains an unsafe filename.")
        if filename in expected:
            raise ValueError("Client runtime package manifest contains duplicate filenames.")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise ValueError(f"Client runtime package size is invalid for {filename}.")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise ValueError(f"Client runtime package checksum is invalid for {filename}.")
        expected.add(filename)
        path = root / filename
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Client runtime package file is missing or unsafe: {filename}")
        data = path.read_bytes()
        actual = hashlib.sha256(data).hexdigest()
        if len(data) != size or actual != digest:
            raise ValueError(f"Client runtime package integrity check failed: {filename}")
        verified.append({"filename": filename, "size_bytes": size, "sha256": actual})
    if execution_enabled is True and not {"task-contract.json", "execution-authorization.json"}.issubset(expected):
        raise ValueError("Execution-enabled packages require a task contract and signed authorization file.")
    secret_env = root / ".env"
    if secret_env.exists() and (secret_env.is_symlink() or not secret_env.is_file()):
        raise ValueError("Client .env secret configuration must be a regular file.")
    actual_names = {child.name for child in root.iterdir() if child.name != ".env"}
    if actual_names != expected:
        raise ValueError("Client runtime package contains missing or unexpected entries.")
    return {
        "status": "verified",
        "execution_authorization_present": "execution-authorization.json" in expected,
        "project_id": project_id,
        "project_code": project_code,
        "file_count": len(verified),
        "files": verified,
    }


def write_client_runtime_package(
    package: dict[str, Any],
    destination: str | Path,
    *,
    write_coordinator,
) -> dict[str, Any]:
    """Atomically export a standalone runtime scaffold with a verifiable manifest."""
    if write_coordinator is None:
        raise RuntimeError("Client runtime package writes require the shared storage write coordinator.")
    if not isinstance(package, dict) or package.get("package_status") != "generated_scaffold":
        raise ValueError("A generated client runtime package is required.")
    project_id = package.get("project_id")
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("Client runtime package requires a project_id.")
    if package.get("task_contract_execution_enabled") not in (None, False):
        raise ValueError("Client runtime task execution must remain disabled.")
    files = package.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("Package contains no files.")

    with write_coordinator.writer():
        target = Path(destination).expanduser()
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Refusing to overwrite existing client runtime directory: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target = target.resolve()
        staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=str(target.parent)))
        entries = []
        try:
            for filename, content in sorted(files.items()):
                if not _safe_runtime_filename(filename) or not isinstance(content, str):
                    raise ValueError("Package contains an unsafe runtime file entry.")
                data = content.encode("utf-8")
                path = staging / filename
                with path.open("xb") as handle:
                    handle.write(data)
                entries.append({
                    "filename": filename,
                    "size_bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                })
            manifest = {
                key: value for key, value in package.items() if key != "files"
            }
            manifest["files"] = entries
            with (staging / "manifest.json").open("x", encoding="utf-8") as handle:
                json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
                handle.write("\n")
            verify_client_runtime_package(staging)
            os.replace(staging, target)
            verification = verify_client_runtime_package(target)
        except Exception:
            if staging.exists():
                for child in staging.iterdir():
                    if child.is_file() or child.is_symlink():
                        child.unlink()
                staging.rmdir()
            raise

    return {
        "status": "exported",
        "project_id": project_id,
        "project_code": package.get("project_code"),
        "directory": str(target),
        "manifest": str(target / "manifest.json"),
        "file_count": len(entries),
        "files": entries,
        "integrity_verification": verification,
        "production_ready": False,
    }