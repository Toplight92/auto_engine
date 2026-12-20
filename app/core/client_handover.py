"""Evidence-gated client ownership and handover records.

Handover is separate from deployment and independence verification. This
module records evidence supplied by the delivery workflow; it does not itself
transfer provider accounts, credentials, repositories, or legal ownership.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


@dataclass(frozen=True)
class ClientHandoverEvidence:
    """References and checks proving that a client handover was completed."""

    artifact_export: dict[str, Any]
    qa_passed: bool
    client_acceptance_reference: str
    ownership_transfer_reference: str
    delivery_mode: str
    operations_guide_reference: str
    limitations_acknowledged: bool
    deployment_status: Optional[str] = None
    deployment_health_verified: bool = False


@dataclass
class ClientHandoverResult:
    """Outcome of an evidence-gated client handover attempt."""

    project_id: str
    project_code: str
    status: str
    handed_over: bool
    independence_verified: bool = False
    blockers: list[str] = field(default_factory=list)
    handover_reference: Optional[str] = None
    handed_over_at: Optional[str] = None


SUPPORTED_DELIVERY_MODES = {"file_delivery", "source_repository", "hosted_application", "automation"}


def validate_handover_evidence(
    project: Project,
    evidence: ClientHandoverEvidence,
) -> list[str]:
    """Return blockers; an empty list means the handover evidence is sufficient."""
    blockers: list[str] = []
    export = evidence.artifact_export if isinstance(evidence.artifact_export, dict) else {}

    if export.get("status") != "exported":
        blockers.append("Actual client artifacts have not been exported.")
    if export.get("project_id") != project.project_id:
        blockers.append("Artifact export does not belong to this project.")
    if not isinstance(project.project_code, str) or not project.project_code.strip():
        blockers.append("Permanent project code is missing from the project record.")
    if export.get("project_code") != project.project_code:
        blockers.append("Artifact export project code does not match the permanent project code.")
    count = export.get("artifact_count")
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        blockers.append("Artifact export contains no verified deliverables.")
    if not evidence.qa_passed:
        blockers.append("Quality assurance has not passed.")
    if not evidence.client_acceptance_reference.strip():
        blockers.append("Client acceptance evidence is missing.")
    if not evidence.ownership_transfer_reference.strip():
        blockers.append("Client ownership/access transfer evidence is missing.")
    if evidence.delivery_mode not in SUPPORTED_DELIVERY_MODES:
        blockers.append("Delivery mode is unsupported or unspecified.")
    if not evidence.operations_guide_reference.strip():
        blockers.append("Client operating instructions are missing.")
    if not evidence.limitations_acknowledged:
        blockers.append("Known limitations have not been acknowledged.")

    if evidence.delivery_mode in {"hosted_application", "automation"}:
        if evidence.deployment_status != "DEPLOYMENT_HEALTHY":
            blockers.append("Hosted product deployment is not verified healthy.")
        if evidence.deployment_health_verified is not True:
            blockers.append("Provider health verification is missing.")

    return blockers


class ClientHandoverManager:
    """Record handover only when the required client-facing evidence exists."""

    def __init__(self, project_memory: Optional[ProjectMemory] = None) -> None:
        self.project_memory = project_memory or ProjectMemory()

    def hand_over(
        self,
        project: Project,
        evidence: ClientHandoverEvidence,
    ) -> ClientHandoverResult:
        blockers = validate_handover_evidence(project, evidence)
        if blockers:
            result = ClientHandoverResult(
                project_id=project.project_id,
                project_code=project.project_code or "",
                status="HANDOVER_BLOCKED",
                handed_over=False,
                blockers=blockers,
            )
            project.agent_outputs["client_handover"] = asdict(result)
            project.updated_at = datetime.now(timezone.utc).isoformat()
            self.project_memory.save_project(project)
            self.project_memory.record_event(
                project.project_id,
                event_type="client_handover_blocked",
                details=asdict(result),
            )
            return result

        timestamp = datetime.now(timezone.utc).isoformat()
        reference = f"HANDOVER-{project.project_id}-{timestamp.replace(':', '').replace('-', '')}"
        result = ClientHandoverResult(
            project_id=project.project_id,
            project_code=project.project_code or "",
            status="HANDED_OVER",
            handed_over=True,
            independence_verified=False,
            handover_reference=reference,
            handed_over_at=timestamp,
        )
        project.agent_outputs["client_handover"] = {
            **asdict(result),
            "evidence": {
                "artifact_export": {
                    "project_id": evidence.artifact_export.get("project_id"),
                    "project_code": evidence.artifact_export.get("project_code"),
                    "artifact_count": evidence.artifact_export.get("artifact_count"),
                    "manifest": evidence.artifact_export.get("manifest"),
                },
                "qa_passed": evidence.qa_passed,
                "client_acceptance_reference": evidence.client_acceptance_reference,
                "ownership_transfer_reference": evidence.ownership_transfer_reference,
                "delivery_mode": evidence.delivery_mode,
                "operations_guide_reference": evidence.operations_guide_reference,
                "limitations_acknowledged": evidence.limitations_acknowledged,
                "deployment_status": evidence.deployment_status,
                "deployment_health_verified": evidence.deployment_health_verified,
            },
        }
        project.current_stage = "handed_over"
        project.status = "handed_over"
        project.updated_at = timestamp
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type="client_handover_completed",
            details=project.agent_outputs["client_handover"],
        )
        return result
