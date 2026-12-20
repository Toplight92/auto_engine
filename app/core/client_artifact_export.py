"""Export real pipeline outputs as a verifiable client deliverables package.

This module exports only explicitly selected outputs. It never treats a
checklist or a generated runtime scaffold as a finished client deliverable.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from functools import wraps
from dataclasses import fields, is_dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.core.analytics.reporting import export_records_csv


_SECRET_KEY_PARTS = (
    "secret", "password", "token", "api_key", "apikey",
    "authorization", "credential", "private_key",
)
_ARTIFACT_NAMES = {
    "requirements": "requirements.json",
    "classification": "classification.json",
    "architecture": "architecture.json",
    "workflow": "workflow.json",
    "integration_plan": "integration-plan.json",
    "implementation": "implementation-results.json",
    "execution_validation": "execution-validation.json",
    "data_analysis_report": "data-analysis-report.json",
    "design_specification": "design-specification.json",
    "design_artifacts": "design-artifacts.json",
    "marketing_specification": "marketing-specification.json",
    "interior_specification": "interior-specification.json",
    "qa_plan": "qa-plan.json",
    "documentation": "documentation.json",
}
_ARTIFACT_FILENAME = re.compile(r"[a-z0-9][a-z0-9-]*\.(?:json|csv)\Z")
_SHA256 = re.compile(r"[a-f0-9]{64}\Z")


def _jsonable(value: Any, *, key: str = "") -> Any:
    """Convert known structured outputs to JSON-safe values with key redaction."""
    normalized_key = key.casefold().replace("-", "_")
    if any(part in normalized_key for part in _SECRET_KEY_PARTS):
        return "[REDACTED]"
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _jsonable(getattr(value, item.name), key=item.name)
            for item in fields(value)
            if not item.name.startswith("_")
        }
    if isinstance(value, dict):
        return {
            str(item_key): _jsonable(item, key=str(item_key))
            for item_key, item in value.items()
            if not str(item_key).startswith("_")
        }
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    raise TypeError(
        f"Unsupported artifact value type: {type(value).__name__}"
    )


def _safe_project_id(project_id: str) -> str:
    if not isinstance(project_id, str) or not project_id.strip():
        raise ValueError("A non-empty project_id is required.")
    safe = re.sub(r"[^a-zA-Z0-9_-]+", "-", project_id.strip()).strip("-_")
    if not safe:
        raise ValueError("project_id does not contain a safe filename.")
    return safe[:80]


def build_client_artifact_package(
    *,
    project_id: str,
    project_code: str,
    client_name: str | None,
    outputs: dict[str, Any],
) -> dict[str, Any]:
    """Build a package from actual, non-empty pipeline outputs."""
    if not isinstance(project_code, str) or not project_code.strip():
        raise ValueError("A non-empty permanent project_code is required.")
    if not isinstance(outputs, dict):
        raise ValueError("outputs must be a dictionary.")
    files: dict[str, str] = {}
    for output_name, filename in _ARTIFACT_NAMES.items():
        value = outputs.get(output_name)
        if value is None or value is False:
            continue
        payload = _jsonable(value)
        if payload is None:
            continue
        files[filename] = json.dumps(
            payload, ensure_ascii=False, indent=2, sort_keys=True
        ) + "\n"

    cleaned_records = outputs.get("analysis_records")
    if cleaned_records is not None:
        files["cleaned-data.csv"] = export_records_csv(cleaned_records)

    if not files:
        raise ValueError("No exportable client deliverables were supplied.")

    return {
        "schema_version": "1.0",
        "project_id": project_id,
        "project_code": project_code.strip(),
        "project_directory": _safe_project_id(project_id),
        "client_name": client_name or "Client",
        "package_status": "exportable_artifacts",
        "production_ready": False,
        "auto_engine_runtime_dependency": False,
        "files": files,
        "limitations": [
            "Exported files are pipeline outputs, not proof of production deployment.",
            "Client acceptance, deployment, handover and independent operation checks remain separate steps.",
            "Sensitive values under recognized credential and secret field names are redacted.",
        ],
    }


def verify_client_artifact_package(directory: str | Path) -> dict[str, Any]:
    """Verify a written package against its manifest without trusting manifest claims.

    The verifier rejects symlinks, unexpected entries, duplicate or unsafe file
    names, malformed metadata, size mismatches, and SHA-256 mismatches.
    """
    root = Path(directory).expanduser()
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Artifact package path must be a real directory.")
    root = root.resolve()
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise ValueError("Artifact package manifest is missing or unsafe.")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError("Artifact package manifest is not valid UTF-8 JSON.") from exc

    if not isinstance(manifest, dict):
        raise ValueError("Artifact package manifest must be a JSON object.")
    if manifest.get("schema_version") != "1.0":
        raise ValueError("Unsupported artifact package schema version.")
    if manifest.get("package_status") != "exportable_artifacts":
        raise ValueError("Artifact package status is invalid.")
    project_id = manifest.get("project_id")
    if not isinstance(project_id, str):
        raise ValueError("Artifact package project_id is invalid.")
    project_code = manifest.get("project_code")
    if not isinstance(project_code, str) or not project_code.strip():
        raise ValueError("Artifact package permanent project_code is invalid.")
    if manifest.get("project_directory") != _safe_project_id(project_id):
        raise ValueError("Artifact package project identity does not match its directory.")

    entries = manifest.get("files")
    count = manifest.get("artifact_count")
    if not isinstance(entries, list) or not entries:
        raise ValueError("Artifact package manifest contains no file entries.")
    if isinstance(count, bool) or not isinstance(count, int) or count != len(entries):
        raise ValueError("Artifact package artifact_count does not match its file list.")

    expected_names = {"manifest.json"}
    verified_files = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Artifact package contains an invalid file entry.")
        filename = entry.get("filename")
        size_bytes = entry.get("size_bytes")
        digest = entry.get("sha256")
        if (
            not isinstance(filename, str)
            or not _ARTIFACT_FILENAME.fullmatch(filename)
            or filename == "manifest.json"
        ):
            raise ValueError("Artifact package contains an unsafe filename.")
        if filename in expected_names:
            raise ValueError("Artifact package manifest contains duplicate filenames.")
        if isinstance(size_bytes, bool) or not isinstance(size_bytes, int) or size_bytes < 0:
            raise ValueError(f"Artifact size is invalid for {filename}.")
        if not isinstance(digest, str) or not _SHA256.fullmatch(digest):
            raise ValueError(f"Artifact checksum is invalid for {filename}.")

        expected_names.add(filename)
        artifact_path = root / filename
        if artifact_path.is_symlink() or not artifact_path.is_file():
            raise ValueError(f"Artifact is missing or unsafe: {filename}")
        data = artifact_path.read_bytes()
        actual_digest = hashlib.sha256(data).hexdigest()
        if len(data) != size_bytes:
            raise ValueError(f"Artifact size mismatch: {filename}")
        if actual_digest != digest:
            raise ValueError(f"Artifact checksum mismatch: {filename}")
        verified_files.append({
            "filename": filename,
            "size_bytes": size_bytes,
            "sha256": actual_digest,
        })

    actual_names = {child.name for child in root.iterdir()}
    if actual_names != expected_names:
        raise ValueError("Artifact package contains missing or unexpected directory entries.")

    return {
        "status": "verified",
        "project_id": project_id,
        "project_code": project_code,
        "artifact_count": len(verified_files),
        "files": verified_files,
    }


def _coordinate_artifact_write(method):
    """Use the project store's shared lock for every deliverable mutation."""
    @wraps(method)
    def wrapped(*args, **kwargs):
        coordinator = kwargs.get("write_coordinator")
        if coordinator is None:
            raise RuntimeError(
                "Client deliverable writes require the shared storage write coordinator."
            )
        with coordinator.writer():
            return method(*args, **kwargs)
    return wrapped


@_coordinate_artifact_write
def write_client_artifact_package(
    package: dict[str, Any],
    destination: str | Path,
    *,
    write_coordinator,
) -> dict[str, Any]:
    """Write a new package directory atomically; never overwrite existing data."""
    if not isinstance(package, dict) or package.get("package_status") != "exportable_artifacts":
        raise ValueError("A valid client artifact package is required.")
    files = package.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError("Package contains no artifact files.")

    target = Path(destination).expanduser().resolve()
    if target.exists():
        raise FileExistsError(f"Refusing to overwrite existing artifact package: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)

    staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=str(target.parent)))
    manifest_files = []
    try:
        for filename, content in sorted(files.items()):
            if (
                not isinstance(filename, str)
                or not _ARTIFACT_FILENAME.fullmatch(filename)
                or filename == "manifest.json"
                or not isinstance(content, str)
            ):
                raise ValueError("Package contains an unsafe artifact entry.")
            data = content.encode("utf-8")
            path = staging / filename
            with path.open("xb") as handle:
                handle.write(data)
            manifest_files.append({
                "filename": filename,
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            })

        manifest = {
            key: value for key, value in package.items() if key != "files"
        }
        manifest["files"] = manifest_files
        manifest["artifact_count"] = len(manifest_files)
        manifest_path = staging / "manifest.json"
        with manifest_path.open("x", encoding="utf-8") as handle:
            json.dump(manifest, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")

        verify_client_artifact_package(staging)
        os.replace(staging, target)
        verification = verify_client_artifact_package(target)
    except Exception:
        if staging.exists():
            for child in staging.iterdir():
                if child.is_file() or child.is_symlink():
                    child.unlink()
            staging.rmdir()
        raise

    return {
        "status": "exported",
        "project_id": package["project_id"],
        "project_code": package["project_code"],
        "directory": str(target),
        "artifact_count": len(manifest_files),
        "manifest": str(target / "manifest.json"),
        "files": manifest_files,
        "integrity_verification": verification,
        "production_ready": False,
    }
