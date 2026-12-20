"""Verify that a handed-over client product operates independently.

The verifier runs explicit probes against the client's runtime through an
injected adapter. It never treats a handover record or deployment trigger as
proof of independence.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Optional, Protocol

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


@dataclass(frozen=True)
class IndependenceProbe:
    """Result of one client-runtime independence probe."""

    name: str
    passed: bool
    details: str = ""


class ClientRuntimeProbeAdapter(Protocol):
    """Provider/runtime-specific probes, executed without Auto Engine services."""

    def auto_engine_disconnected(self, project: Project) -> IndependenceProbe: ...
    def runtime_health(self, project: Project) -> IndependenceProbe: ...
    def client_operation(self, project: Project) -> IndependenceProbe: ...
    def persistence_after_restart(self, project: Project) -> IndependenceProbe: ...
    def scheduled_work(self, project: Project) -> IndependenceProbe: ...
    def essential_integrations(self, project: Project) -> IndependenceProbe: ...


@dataclass
class IndependenceVerificationResult:
    project_id: str
    project_code: str
    status: str
    verified: bool
    checks: list[IndependenceProbe] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    verified_at: Optional[str] = None


class ClientIndependenceVerifier:
    """Run and persist independence checks for an already handed-over project."""

    def __init__(
        self,
        adapter: ClientRuntimeProbeAdapter,
        project_memory: Optional[ProjectMemory] = None,
    ) -> None:
        if adapter is None:
            raise ValueError("A client runtime probe adapter is required.")
        self.adapter = adapter
        self.project_memory = project_memory or ProjectMemory()

    def verify(self, project: Project) -> IndependenceVerificationResult:
        handover = project.agent_outputs.get("client_handover", {})
        if not isinstance(handover, dict) or handover.get("handed_over") is not True:
            raise ValueError("Client project must be handed over before independence testing.")

        if handover.get("project_code") != project.project_code:
            raise ValueError("Handover permanent project code does not match the project record.")
        export_evidence = handover.get("evidence", {}).get("artifact_export", {})
        if not isinstance(export_evidence, dict) or export_evidence.get("project_code") != project.project_code:
            raise ValueError("Handover artifact project code does not match the project record.")

        delivery_mode = handover.get("evidence", {}).get("delivery_mode")
        methods = [
            ("auto_engine_disconnected", self.adapter.auto_engine_disconnected),
            ("runtime_health", self.adapter.runtime_health),
            ("client_operation", self.adapter.client_operation),
            ("persistence_after_restart", self.adapter.persistence_after_restart),
        ]
        if delivery_mode in {"hosted_application", "automation"}:
            methods.extend([
                ("scheduled_work", self.adapter.scheduled_work),
                ("essential_integrations", self.adapter.essential_integrations),
            ])

        checks: list[IndependenceProbe] = []
        blockers: list[str] = []
        for index, (name, probe_method) in enumerate(methods):
            try:
                probe = probe_method(project)
                if not isinstance(probe, IndependenceProbe):
                    raise TypeError("Probe adapter returned an invalid result.")
                if probe.name != name:
                    raise ValueError("Probe result name does not match requested check.")
                checks.append(probe)
                if not probe.passed:
                    blockers.append(f"Independence check failed: {name}.")
            except Exception as exc:
                checks.append(IndependenceProbe(
                    name=name,
                    passed=False,
                    details=f"Probe unavailable: {type(exc).__name__}",
                ))
                blockers.append(f"Independence check unavailable: {name}.")

            # Do not exercise the product while Auto Engine may still be
            # connected. The disconnect check is a hard prerequisite.
            if index == 0 and (not checks[-1].passed):
                blockers.append(
                    "Runtime probes were skipped because Auto Engine disconnection was not confirmed."
                )
                break

        verified = not blockers and len(checks) == len(methods)
        timestamp = datetime.now(timezone.utc).isoformat()
        result = IndependenceVerificationResult(
            project_id=project.project_id,
            project_code=project.project_code or "",
            status="INDEPENDENCE_VERIFIED" if verified else "INDEPENDENCE_NOT_VERIFIED",
            verified=verified,
            checks=checks,
            blockers=blockers,
            verified_at=timestamp if verified else None,
        )
        project.agent_outputs["independence_verification"] = asdict(result)
        if verified:
            project.current_stage = "independence_verified"
            project.status = "independence_verified"
        project.updated_at = timestamp
        self.project_memory.save_project(project)
        self.project_memory.record_event(
            project.project_id,
            event_type="client_independence_verified" if verified else "client_independence_check_failed",
            details=asdict(result),
        )
        return result
