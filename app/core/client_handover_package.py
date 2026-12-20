"""Build a client-facing handover package from recorded, verified evidence.

The package contains references and integrity metadata, never provider credentials.
It does not itself transfer accounts, legal ownership, or prove independence.
"""
from __future__ import annotations
import json
import os
import tempfile
from pathlib import Path
from typing import Any
from app.core.client_artifact_export import verify_client_artifact_package
from app.core.models import Project


def _required_text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} is required to build a client handover package.")
    return value.strip()


def build_client_handover_package(project: Project) -> dict[str, Any]:
    """Build a sanitized package from a successfully handed-over project."""
    record = project.agent_outputs.get("client_handover")
    if not isinstance(record, dict) or record.get("handed_over") is not True:
        raise ValueError("A successfully recorded client handover is required.")
    project_code = _required_text(project.project_code, "Permanent project code")
    if record.get("project_id") != project.project_id or record.get("project_code") != project_code:
        raise ValueError("Handover project identity does not match the project record.")
    evidence = record.get("evidence")
    if not isinstance(evidence, dict):
        raise ValueError("Recorded handover evidence is missing.")
    export = evidence.get("artifact_export")
    if not isinstance(export, dict):
        raise ValueError("Artifact export evidence is missing.")
    if export.get("project_id") != project.project_id or export.get("project_code") != project_code:
        raise ValueError("Artifact export identity does not match the project.")
    manifest = Path(_required_text(export.get("manifest"), "Artifact manifest")).expanduser()
    if manifest.name != "manifest.json":
        raise ValueError("Artifact manifest must be the package manifest.json.")
    verified = verify_client_artifact_package(manifest.parent)
    if verified.get("project_id") != project.project_id or verified.get("project_code") != project_code:
        raise ValueError("Verified artifact package identity does not match the project.")
    if verified.get("artifact_count") != export.get("artifact_count"):
        raise ValueError("Verified artifact count does not match handover evidence.")
    for key, label in (
        ("client_acceptance_reference", "Client acceptance reference"),
        ("ownership_transfer_reference", "Ownership transfer reference"),
        ("operations_guide_reference", "Operations guide reference"),
        ("delivery_mode", "Delivery mode"),
    ):
        _required_text(evidence.get(key), label)
    if evidence.get("qa_passed") is not True or evidence.get("limitations_acknowledged") is not True:
        raise ValueError("QA must pass and known limitations must be acknowledged.")

    independence = project.agent_outputs.get("independence_verification", {})
    if not isinstance(independence, dict):
        independence = {}
    independent = (
        independence.get("verified") is True
        and independence.get("project_id") == project.project_id
        and independence.get("project_code") == project_code
        and independence.get("status") in {"INDEPENDENCE_VERIFIED", "INDEPENDENT_OPERATION_VERIFIED"}
    )
    checks = independence.get("checks", [])
    safe_checks = [
        {"name": item["name"], "passed": item.get("passed") is True}
        for item in checks
        if isinstance(item, dict) and isinstance(item.get("name"), str)
    ] if isinstance(checks, list) else []
    payload = {
        "schema_version": "1.0",
        "project": {
            "project_id": project.project_id,
            "project_code": project_code,
            "client_name": project.client_name or "Client",
            "title": project.title or project.description or "Client deliverable",
        },
        "handover": {
            "status": "HANDED_OVER",
            "reference": _required_text(record.get("handover_reference"), "Handover reference"),
            "handed_over_at": record.get("handed_over_at"),
            "delivery_mode": evidence["delivery_mode"],
            "client_acceptance_reference": evidence["client_acceptance_reference"],
            "ownership_transfer_reference": evidence["ownership_transfer_reference"],
            "operations_guide_reference": evidence["operations_guide_reference"],
            "qa_passed": True,
            "limitations_acknowledged": True,
            "deployment_status": evidence.get("deployment_status"),
            "deployment_health_verified": evidence.get("deployment_health_verified") is True,
        },
        "artifacts": verified,
        "independence": {
            "status": "INDEPENDENCE_VERIFIED" if independent else "NOT_VERIFIED",
            "verified": independent,
            "verified_at": independence.get("verified_at") if independent else None,
            "checks": safe_checks,
        },
        "important_notice": (
            "This package records handover evidence and verifies exported artifact files. "
            "It does not itself transfer accounts or legal ownership. Handover is not proof "
            "of independent operation. Independence is verified only when separate checks "
            "pass with Auto Engine stopped or disconnected."
        ),
    }
    return {
        "payload": payload,
        "files": {
            "CLIENT-HANDOVER.md": _render_markdown(payload),
            "handover.json": json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        },
    }


def _render_markdown(payload: dict[str, Any]) -> str:
    project, handover = payload["project"], payload["handover"]
    artifacts, independence = payload["artifacts"], payload["independence"]
    lines = [
        f"# Client handover — {project['title']}", "",
        f"- **Client:** {project['client_name']}",
        f"- **Project code:** {project['project_code']}",
        f"- **Handover reference:** {handover['reference']}",
        f"- **Handover status:** {handover['status']}",
        f"- **Delivery mode:** {handover['delivery_mode']}", "",
        "## Delivered artifacts", "",
        f"Verified artifact count: {artifacts['artifact_count']}", "",
    ]
    for item in artifacts["files"]:
        lines.append(f"- {item['filename']} — {item['size_bytes']} bytes — SHA-256 {item['sha256']}")
    lines.extend([
        "", "## Client transfer and operating references", "",
        f"- Client acceptance: {handover['client_acceptance_reference']}",
        f"- Ownership/access transfer: {handover['ownership_transfer_reference']}",
        f"- Operating instructions: {handover['operations_guide_reference']}",
        "- QA passed: Yes", "- Known limitations acknowledged: Yes",
        "", "## Independent operation", "",
        f"**{independence['status']}**", "",
        "A completed handover does not prove independent operation. Do not claim independence "
        "unless the separate verification record confirms Auto Engine was stopped or disconnected "
        "and all required client-runtime checks passed.",
        "", "## Important notice", "", payload["important_notice"], "",
        "Transfer credentials only through an approved secret-sharing or account-invitation process. "
        "Never add secrets to this document.", "",
    ])
    return "\n".join(lines)


def write_client_handover_package(package: dict[str, Any], destination: str | Path, *, write_coordinator) -> dict[str, Any]:
    """Atomically publish a new handover directory without overwriting prior records."""
    if write_coordinator is None:
        raise ValueError("A shared storage write coordinator is required.")
    files = package.get("files") if isinstance(package, dict) else None
    if not isinstance(files, dict) or set(files) != {"CLIENT-HANDOVER.md", "handover.json"}:
        raise ValueError("A valid client handover package is required.")
    target = Path(destination).expanduser().resolve()
    with write_coordinator.writer():
        if target.exists() or target.is_symlink():
            raise FileExistsError(f"Refusing to overwrite existing handover package: {target}")
        target.parent.mkdir(parents=True, exist_ok=True)
        staging = Path(tempfile.mkdtemp(prefix=f".{target.name}.", dir=str(target.parent)))
        try:
            for filename, content in files.items():
                if not isinstance(content, str):
                    raise ValueError("Handover package files must be UTF-8 text.")
                with (staging / filename).open("x", encoding="utf-8") as handle:
                    handle.write(content)
            os.replace(staging, target)
        except Exception:
            if staging.exists():
                for child in staging.iterdir():
                    if child.is_file() or child.is_symlink():
                        child.unlink()
                staging.rmdir()
            raise
    return {
        "status": "HANDOVER_PACKAGE_WRITTEN",
        "project_id": package["payload"]["project"]["project_id"],
        "project_code": package["payload"]["project"]["project_code"],
        "directory": str(target),
        "files": sorted(files),
        "independence_verified": package["payload"]["independence"]["verified"],
    }
