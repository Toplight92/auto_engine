"""Persistent deployment audit history for the Auto Engine pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.core.deployment import DeploymentResult
from app.core.deployment_authorization import DeploymentAuthorizationResult
from app.core.models import Project
from app.memory.project_memory import ProjectMemory
from app.core.state import EngineState, engine_state


@dataclass
class DeploymentAuditRecord:
    """Structured record of one deployment attempt."""

    audit_id: str
    project_id: str
    timestamp: str
    authorization_status: str
    authorized: bool
    deployment_status: str
    deployment_mode: str
    success: bool
    message: str = ""
    error: Optional[str] = None
    steps: List[Dict[str, Any]] = field(default_factory=list)
    target: Optional[Dict[str, Any]] = None
    provider: Optional[str] = None
    provider_project_id: Optional[str] = None
    environment_id: Optional[str] = None
    deployment_id: Optional[str] = None
    rollback_deployment_id: Optional[str] = None
    triggered_at: Optional[str] = None
    provider: Optional[str] = None
    provider_project_id: Optional[str] = None
    environment_id: Optional[str] = None
    deployment_id: Optional[str] = None
    rollback_deployment_id: Optional[str] = None
    triggered_at: Optional[str] = None


class DeploymentAudit:
    """Record deployment attempts in persistent project history."""

    name = "deployment_audit"

    def __init__(
        self,
        state: Optional[EngineState] = None,
        project_memory: Optional[ProjectMemory] = None,
    ) -> None:
        self.state = state or engine_state
        self.project_memory = project_memory or ProjectMemory()

    def record(
        self,
        project: Project,
        authorization: DeploymentAuthorizationResult,
        deployment_result: DeploymentResult,
    ) -> DeploymentAuditRecord:
        """Record one deployment authorization and execution attempt."""

        timestamp = datetime.now(timezone.utc).isoformat()

        audit_id = (
            f"DEP-AUDIT-"
            f"{project.project_id}-"
            f"{timestamp.replace(':', '').replace('-', '').replace('+00:00', '')}"
        )

        steps = [
            {
                "step_id": step.step_id,
                "name": step.name,
                "status": step.status,
                "details": step.details,
            }
            for step in deployment_result.steps
        ]

        record = DeploymentAuditRecord(
            audit_id=audit_id,
            project_id=project.project_id,
            timestamp=timestamp,
            authorization_status=authorization.status,
            authorized=authorization.authorized,
            deployment_status=deployment_result.status,
            deployment_mode=deployment_result.mode,
            success=deployment_result.success,
            message=deployment_result.message,
            error=deployment_result.error,
            steps=steps,
            target=deployment_result.target,
            provider=deployment_result.provider,
            provider_project_id=deployment_result.provider_project_id,
            environment_id=deployment_result.environment_id,
            deployment_id=deployment_result.deployment_id,
            rollback_deployment_id=deployment_result.rollback_deployment_id,
            triggered_at=deployment_result.triggered_at,
            provider=deployment_result.provider,
            provider_project_id=deployment_result.provider_project_id,
            environment_id=deployment_result.environment_id,
            deployment_id=deployment_result.deployment_id,
            rollback_deployment_id=deployment_result.rollback_deployment_id,
            triggered_at=deployment_result.triggered_at,
        )

        self.project_memory.record_event(
            project.project_id,
            event_type="deployment_audit",
            details=asdict(record),
        )

        self.state.set_agent(self.name)
        self.state.set_action("deployment_audit_recorded")

        return record

    def get_history(
        self,
        project_id: str,
    ) -> List[Dict[str, Any]]:
        """Return deployment audit records for a project."""

        history = self.project_memory.get_history(project_id)

        return [
            event["details"]
            for event in history
            if event.get("event_type") == "deployment_audit"
        ]


deployment_audit = DeploymentAudit()
