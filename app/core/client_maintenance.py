"""Separate, client-authorized maintenance engagements after product handover.

This module records authorization and change evidence. It never stores
credentials, opens provider sessions, or reconnects Auto Engine to a product.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone, timedelta
from typing import Any, Optional
from uuid import uuid4

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


ALLOWED_MAINTENANCE_ACTIONS = {"diagnose", "patch", "upgrade", "deploy", "rollback"}
MUTATING_ACTIONS = {"patch", "upgrade", "deploy", "rollback"}


class MaintenanceEngagementError(ValueError):
    """Raised when maintenance authorization or evidence is invalid."""


@dataclass(frozen=True)
class MaintenanceAuthorization:
    project_id: str
    authorized_by: str
    authorization_reference: str
    scope: list[str]
    allowed_actions: list[str]
    access_reference: str
    authorized_at: str
    expires_at: str


@dataclass(frozen=True)
class MaintenanceChangeEvidence:
    scope_item: str
    action: str
    summary: str
    version_before: str
    version_after: str
    tests_passed: bool
    test_evidence_reference: str
    delivery_reference: str
    rollback_reference: Optional[str] = None


@dataclass(frozen=True)
class MaintenanceClosureEvidence:
    client_return_reference: str
    access_revocation_reference: str
    final_version: Optional[str] = None


@dataclass
class MaintenanceEngagementResult:
    project_id: str
    engagement_id: str
    status: str
    authorized: bool
    blockers: list[str] = field(default_factory=list)


def _parse_timestamp(value: str, label: str) -> datetime:
    if not isinstance(value, str):
        raise MaintenanceEngagementError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("timezone required")
        return parsed.astimezone(timezone.utc)
    except ValueError:
        raise MaintenanceEngagementError(
            f"{label} must be a timezone-aware ISO-8601 timestamp."
        ) from None


class ClientMaintenanceManager:
    """Open, track, and close explicitly authorized maintenance engagements."""

    def __init__(self, project_memory: Optional[ProjectMemory] = None) -> None:
        self.project_memory = project_memory or ProjectMemory()

    @staticmethod
    def _engagements(project: Project) -> list[dict[str, Any]]:
        items = project.agent_outputs.get("maintenance_engagements", [])
        if not isinstance(items, list):
            raise MaintenanceEngagementError("Project maintenance history is malformed.")
        return items

    def open_engagement(
        self,
        project: Project,
        authorization: MaintenanceAuthorization,
    ) -> MaintenanceEngagementResult:
        handover = project.agent_outputs.get("client_handover", {})
        if not isinstance(handover, dict) or handover.get("handed_over") is not True:
            raise MaintenanceEngagementError(
                "A client product must be handed over before maintenance can be authorized."
            )
        if authorization.project_id != project.project_id:
            raise MaintenanceEngagementError("Maintenance authorization belongs to another project.")
        if not authorization.authorized_by.strip() or not authorization.authorization_reference.strip():
            raise MaintenanceEngagementError("Client authorization identity and reference are required.")
        if not authorization.access_reference.strip():
            raise MaintenanceEngagementError(
                "A reference to time-limited, least-privilege client access is required."
            )
        if not isinstance(authorization.scope, list) or not authorization.scope:
            raise MaintenanceEngagementError("Maintenance scope must contain at least one item.")
        if any(not isinstance(item, str) or not item.strip() for item in authorization.scope):
            raise MaintenanceEngagementError("Maintenance scope items must be non-empty strings.")
        if len(set(authorization.scope)) != len(authorization.scope):
            raise MaintenanceEngagementError("Maintenance scope items must be unique.")
        if not isinstance(authorization.allowed_actions, list) or not authorization.allowed_actions:
            raise MaintenanceEngagementError("At least one maintenance action must be authorized.")
        if any(
            not isinstance(action, str) or action not in ALLOWED_MAINTENANCE_ACTIONS
            for action in authorization.allowed_actions
        ):
            raise MaintenanceEngagementError("Authorization contains an unsupported maintenance action.")
        if len(set(authorization.allowed_actions)) != len(authorization.allowed_actions):
            raise MaintenanceEngagementError("Authorized actions must be unique.")

        authorized_at = _parse_timestamp(authorization.authorized_at, "authorized_at")
        expires_at = _parse_timestamp(authorization.expires_at, "expires_at")
        now = datetime.now(timezone.utc)
        if authorized_at > now + timedelta(minutes=2):
            raise MaintenanceEngagementError("Authorization timestamp cannot be in the future.")
        if expires_at <= now or expires_at <= authorized_at:
            raise MaintenanceEngagementError("Maintenance authorization has expired or has an invalid expiry.")

        engagements = self._engagements(project)
        if any(item.get("status") == "active" for item in engagements if isinstance(item, dict)):
            raise MaintenanceEngagementError("This project already has an active maintenance engagement.")

        engagement_id = f"MAINT-{uuid4().hex[:16].upper()}"
        record = {
            "project_id": project.project_id,
            "engagement_id": engagement_id,
            "status": "active",
            "authorized": True,
            "authorization": {
                "authorized_by": authorization.authorized_by.strip(),
                "authorization_reference": authorization.authorization_reference.strip(),
                "scope": list(authorization.scope),
                "allowed_actions": list(authorization.allowed_actions),
                "access_reference": authorization.access_reference.strip(),
                "authorized_at": authorized_at.isoformat(),
                "expires_at": expires_at.isoformat(),
            },
            "changes": [],
            "opened_at": now.isoformat(),
            "closed_at": None,
        }
        engagements.append(record)
        project.agent_outputs["maintenance_engagements"] = engagements
        project.updated_at = now.isoformat()
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type="client_maintenance_engagement_opened",
            details={
                "engagement_id": engagement_id,
                "authorization_reference": authorization.authorization_reference,
                "scope": authorization.scope,
                "expires_at": expires_at.isoformat(),
            },
        )
        return MaintenanceEngagementResult(
            project_id=project.project_id,
            engagement_id=engagement_id,
            status="active",
            authorized=True,
        )

    def record_change(
        self,
        project: Project,
        engagement_id: str,
        evidence: MaintenanceChangeEvidence,
    ) -> dict[str, Any]:
        record = self._find_active(project, engagement_id)
        authorization = record["authorization"]
        now = datetime.now(timezone.utc)
        if now >= _parse_timestamp(authorization["expires_at"], "authorization expiry"):
            raise MaintenanceEngagementError("Maintenance authorization has expired.")
        if not isinstance(evidence.scope_item, str) or evidence.scope_item not in authorization["scope"]:
            raise MaintenanceEngagementError("Change is outside the client-authorized scope.")
        if not isinstance(evidence.action, str) or evidence.action not in authorization["allowed_actions"]:
            raise MaintenanceEngagementError("Change action was not authorized by the client.")
        if (
            not isinstance(evidence.summary, str) or not evidence.summary.strip()
            or not isinstance(evidence.test_evidence_reference, str)
            or not evidence.test_evidence_reference.strip()
        ):
            raise MaintenanceEngagementError("Change summary and test evidence reference are required.")
        if evidence.action in MUTATING_ACTIONS:
            if not isinstance(evidence.delivery_reference, str) or not evidence.delivery_reference.strip():
                raise MaintenanceEngagementError("A delivery or deployment reference is required.")
            if not isinstance(evidence.rollback_reference, str) or not evidence.rollback_reference.strip():
                raise MaintenanceEngagementError("Mutating changes require a rollback reference.")
        if not isinstance(evidence.tests_passed, bool):
            raise MaintenanceEngagementError("Test outcome must be explicitly true or false.")

        change_id = f"CHANGE-{uuid4().hex[:12].upper()}"
        for previous in record["changes"]:
            if (
                previous.get("scope_item") == evidence.scope_item
                and previous.get("action") == evidence.action
                and previous.get("status") == "blocked"
            ):
                previous["status"] = "superseded"
                previous["superseded_by"] = change_id
        change = {
            **asdict(evidence),
            "change_id": change_id,
            "status": "verified" if evidence.tests_passed else "blocked",
            "recorded_at": now.isoformat(),
        }
        record["changes"].append(change)
        project.agent_outputs["maintenance_engagements"] = self._engagements(project)
        project.updated_at = now.isoformat()
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type="client_maintenance_change_recorded",
            details={
                "engagement_id": engagement_id,
                "change_id": change["change_id"],
                "action": evidence.action,
                "status": change["status"],
            },
        )
        return change

    def close_engagement(
        self,
        project: Project,
        engagement_id: str,
        evidence: MaintenanceClosureEvidence,
    ) -> MaintenanceEngagementResult:
        record = self._find_active(project, engagement_id)
        if any(change.get("status") not in {"verified", "superseded"} for change in record.get("changes", [])):
            raise MaintenanceEngagementError(
                "Every recorded maintenance change must pass its tests before closure."
            )
        if (
            not isinstance(evidence.client_return_reference, str)
            or not evidence.client_return_reference.strip()
        ):
            raise MaintenanceEngagementError("Client return/handover evidence is required.")
        if (
            not isinstance(evidence.access_revocation_reference, str)
            or not evidence.access_revocation_reference.strip()
        ):
            raise MaintenanceEngagementError("Client maintenance access revocation evidence is required.")
        if any(
            change.get("action") in MUTATING_ACTIONS for change in record.get("changes", [])
        ) and (not evidence.final_version or not evidence.final_version.strip()):
            raise MaintenanceEngagementError("Final product version is required after a mutating change.")
        now = datetime.now(timezone.utc)
        record["status"] = "completed"
        record["closure"] = {
            **asdict(evidence),
            "closed_at": now.isoformat(),
        }
        record["closed_at"] = now.isoformat()
        project.agent_outputs["maintenance_engagements"] = self._engagements(project)
        project.updated_at = now.isoformat()
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type="client_maintenance_engagement_closed",
            details={
                "engagement_id": engagement_id,
                "client_return_reference": evidence.client_return_reference,
                "access_revocation_reference": evidence.access_revocation_reference,
            },
        )
        return MaintenanceEngagementResult(
            project_id=project.project_id,
            engagement_id=engagement_id,
            status="completed",
            authorized=True,
        )

    def revoke_engagement(
        self,
        project: Project,
        engagement_id: str,
        *,
        revoked_by: str,
        revocation_reference: str,
    ) -> MaintenanceEngagementResult:
        """Record externally completed access revocation and close the engagement."""
        record = self._find_active(project, engagement_id)
        if not revoked_by.strip() or not revocation_reference.strip():
            raise MaintenanceEngagementError("Revoker identity and access-revocation reference are required.")
        now = datetime.now(timezone.utc)
        record["status"] = "revoked"
        record["revocation"] = {
            "revoked_by": revoked_by.strip(),
            "revocation_reference": revocation_reference.strip(),
            "revoked_at": now.isoformat(),
        }
        record["closed_at"] = now.isoformat()
        project.agent_outputs["maintenance_engagements"] = self._engagements(project)
        project.updated_at = now.isoformat()
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type="client_maintenance_engagement_revoked",
            details={
                "engagement_id": engagement_id,
                "revoked_by": revoked_by,
                "revocation_reference": revocation_reference,
            },
        )
        return MaintenanceEngagementResult(
            project_id=project.project_id,
            engagement_id=engagement_id,
            status="revoked",
            authorized=False,
        )

    def _find_active(self, project: Project, engagement_id: str) -> dict[str, Any]:
        for item in self._engagements(project):
            if isinstance(item, dict) and item.get("engagement_id") == engagement_id:
                if item.get("status") != "active":
                    raise MaintenanceEngagementError("Maintenance engagement is not active.")
                return item
        raise MaintenanceEngagementError("Maintenance engagement was not found.")
