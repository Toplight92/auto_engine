"""Import externally generated, signed client-independence evidence.

This module deliberately does not run probes. A verifier outside the Auto
Engine runtime must stop/disconnect Auto Engine, exercise the client product,
and sign its report. Auto Engine may import the report only after it starts
again. The signing key must never be available to Auto Engine.
"""
from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from typing import Any, Callable, Optional

from app.core.client_independence import (
    IndependenceProbe,
    IndependenceVerificationResult,
)
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


REQUIRED_BASE_CHECKS = {
    "runtime_health",
    "client_operation",
    "persistence_after_restart",
}
REQUIRED_HOSTED_CHECKS = {
    "scheduled_work",
    "essential_integrations",
}


class ExternalIndependenceReportError(ValueError):
    """Raised when an external independence report cannot be trusted."""


class ExternalIndependenceReportImporter:
    """Validate a signed report produced outside the Auto Engine process."""

    def __init__(
        self,
        project_memory: Optional[ProjectMemory] = None,
        *,
        max_report_age: timedelta = timedelta(minutes=15),
    ) -> None:
        self.project_memory = project_memory or ProjectMemory()
        self.max_report_age = max_report_age

    def import_report(
        self,
        project: Project,
        report: dict[str, Any],
        signature_verifier: Callable[[dict[str, Any]], bool],
    ) -> IndependenceVerificationResult:
        handover = project.agent_outputs.get("client_handover", {})
        if not isinstance(handover, dict) or handover.get("handed_over") is not True:
            raise ExternalIndependenceReportError(
                "Client project must be handed over before independence evidence is imported."
            )
        evidence = handover.get("evidence", {})
        if not isinstance(report, dict):
            raise ExternalIndependenceReportError("External report must be an object.")
        if not callable(signature_verifier):
            raise ExternalIndependenceReportError(
                "A trusted public-key signature verifier is required."
            )

        # The verifier callback must use a public key whose private counterpart
        # is held only by the independent verification runner/supervisor.
        try:
            signature_valid = signature_verifier(report)
        except Exception:
            signature_valid = False
        if signature_valid is not True:
            raise ExternalIndependenceReportError(
                "External report signature could not be verified."
            )

        if report.get("project_id") != project.project_id:
            raise ExternalIndependenceReportError("Report project does not match.")
        if not project.project_code or report.get("project_code") != project.project_code:
            raise ExternalIndependenceReportError("Report permanent project code does not match.")
        if handover.get("project_code") != project.project_code:
            raise ExternalIndependenceReportError("Handover permanent project code does not match.")
        artifact_evidence = evidence.get("artifact_export", {})
        if not isinstance(artifact_evidence, dict) or artifact_evidence.get("project_code") != project.project_code:
            raise ExternalIndependenceReportError("Handover artifact project code does not match.")
        if report.get("handover_reference") != handover.get("handover_reference"):
            raise ExternalIndependenceReportError(
                "Report is not bound to this project's recorded handover reference."
            )
        runtime_id = report.get("runtime_id")
        if not isinstance(runtime_id, str) or not runtime_id.strip():
            raise ExternalIndependenceReportError("A client runtime identifier is required.")
        if report.get("auto_engine_state") != "stopped":
            raise ExternalIndependenceReportError(
                "The external report must confirm Auto Engine was stopped."
            )

        issued_at_raw = report.get("issued_at")
        try:
            issued_at = datetime.fromisoformat(
                str(issued_at_raw).replace("Z", "+00:00")
            )
            if issued_at.tzinfo is None or issued_at.utcoffset() is None:
                raise ValueError("timezone required")
        except (TypeError, ValueError):
            raise ExternalIndependenceReportError(
                "Report timestamp must be timezone-aware ISO-8601."
            ) from None
        now = datetime.now(timezone.utc)
        age = now - issued_at.astimezone(timezone.utc)
        if age < timedelta(seconds=-60) or age > self.max_report_age:
            raise ExternalIndependenceReportError(
                "External report is outside the permitted freshness window."
            )

        nonce = report.get("nonce")
        if not isinstance(nonce, str) or len(nonce.strip()) < 16:
            raise ExternalIndependenceReportError(
                "A unique verification nonce is required."
            )
        prior_nonces = project.agent_outputs.get("independence_report_nonces", [])
        if not isinstance(prior_nonces, list):
            prior_nonces = []
        if nonce in prior_nonces:
            raise ExternalIndependenceReportError("This report has already been imported.")

        raw_checks = report.get("checks")
        if not isinstance(raw_checks, list):
            raise ExternalIndependenceReportError("Report checks must be a list.")
        checks: list[IndependenceProbe] = []
        seen: set[str] = set()
        for item in raw_checks:
            if not isinstance(item, dict):
                raise ExternalIndependenceReportError("A report check is malformed.")
            name = item.get("name")
            passed = item.get("passed")
            if not isinstance(name, str) or name in seen or not isinstance(passed, bool):
                raise ExternalIndependenceReportError(
                    "Report check names must be unique and results must be boolean."
                )
            seen.add(name)
            if name not in REQUIRED_BASE_CHECKS | REQUIRED_HOSTED_CHECKS:
                raise ExternalIndependenceReportError("Report contains an unsupported check.")
            details = item.get("details", "")
            if not isinstance(details, str) or len(details) > 300:
                raise ExternalIndependenceReportError("Report check details are invalid or too long.")
            checks.append(IndependenceProbe(
                name=name,
                passed=passed,
                details=details,
            ))

        delivery_mode = evidence.get("delivery_mode")
        required = set(REQUIRED_BASE_CHECKS)
        if delivery_mode in {"hosted_application", "automation"}:
            required.update(REQUIRED_HOSTED_CHECKS)
        missing = required - seen
        if missing:
            raise ExternalIndependenceReportError(
                "External report is missing required checks: " + ", ".join(sorted(missing))
            )

        failed = [check.name for check in checks if not check.passed]
        # A newly imported failed report must never leave an older verified
        # status visible as if the latest verification still passed.
        project.status = "handed_over"
        project.current_stage = "handed_over"
        if failed:
            result = IndependenceVerificationResult(
                project_id=project.project_id,
                project_code=project.project_code or "",
                status="INDEPENDENCE_NOT_VERIFIED",
                verified=False,
                checks=checks,
                blockers=[f"External independence check failed: {name}." for name in failed],
            )
        else:
            result = IndependenceVerificationResult(
                project_id=project.project_id,
                project_code=project.project_code or "",
                status="INDEPENDENCE_VERIFIED",
                verified=True,
                checks=checks,
                blockers=[],
                verified_at=issued_at.astimezone(timezone.utc).isoformat(),
            )
            project.current_stage = "independence_verified"
            project.status = "independence_verified"

        stored = asdict(result)
        stored["nonce"] = nonce
        stored["runtime_id"] = runtime_id
        stored["external_report_imported"] = True
        project.agent_outputs["independence_verification"] = stored
        project.agent_outputs["independence_report_nonces"] = prior_nonces + [nonce]
        project.updated_at = now.isoformat()
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type=(
                "client_independence_verified"
                if result.verified
                else "client_independence_check_failed"
            ),
            details=stored,
        )
        return result
