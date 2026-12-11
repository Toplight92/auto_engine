"""Safe deployment executor for the Auto Engine pipeline.

This module currently supports DRY-RUN deployment only.
It performs no real production deployment actions.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.core.deployment_authorization import DeploymentAuthorizationResult
from app.core.deployment_target import (
    DeploymentTarget,
    validate_deployment_target,
)
from app.core.models import Project
from app.core.state import EngineState, engine_state


@dataclass
class DeploymentStep:
    """Individual deployment step."""

    step_id: str
    name: str
    status: str
    details: str


@dataclass
class DeploymentResult:
    """Result of a deployment execution attempt."""

    project_id: str
    success: bool
    status: str
    mode: str
    steps: List[DeploymentStep] = field(default_factory=list)
    error: Optional[str] = None
    message: str = ""
    target: Optional[Dict[str, Any]] = None


class DeploymentExecutor:
    """Execute deployment plans safely in dry-run mode."""

    name = "deployment"

    def __init__(
        self,
        state: Optional[EngineState] = None,
        dry_run: bool = True,
    ) -> None:
        self.state = state or engine_state
        self.dry_run = dry_run

    def execute(
        self,
        project: Project,
        authorization: DeploymentAuthorizationResult,
        target: Optional[DeploymentTarget] = None,
    ) -> DeploymentResult:
        """Validate and simulate a deployment attempt.

        Real production deployment is intentionally disabled. If a target is
        supplied, its client ownership and project association are validated
        before a simulation can proceed.
        """

        self.state.set_agent(self.name)
        self.state.set_action("deployment_execution_attempt")

        if authorization.project_id != project.project_id:
            return DeploymentResult(
                project_id=project.project_id,
                success=False,
                status="BLOCKED",
                mode="dry_run",
                error="Deployment authorization belongs to a different project.",
                message="Deployment was blocked because the authorization record does not match this project.",
            )

        if not authorization.authorized:
            return DeploymentResult(
                project_id=project.project_id,
                success=False,
                status="BLOCKED",
                mode="dry_run",
                error="Deployment authorization was not granted.",
                message=(
                    "Deployment was blocked because the project is not "
                    "authorized for deployment."
                ),
            )

        target_summary = None
        if target is not None:
            validation = validate_deployment_target(project, target)
            target_summary = {
                "target_type": validation.target_type,
                "provider": validation.provider,
                "target_id": validation.target_id,
                "validation_status": validation.status,
                "checks": list(validation.checks),
                "errors": list(validation.errors),
            }
            if not validation.valid:
                return DeploymentResult(
                    project_id=project.project_id,
                    success=False,
                    status="TARGET_REJECTED",
                    mode="dry_run",
                    error="Deployment target validation failed.",
                    message="Deployment simulation was blocked because the destination could not be verified as client-controlled.",
                    target=target_summary,
                )

        if not self.dry_run:
            return DeploymentResult(
                project_id=project.project_id,
                success=False,
                status="DISABLED",
                mode="production",
                error="Real production deployment is disabled.",
                message=(
                    "Production deployment execution is not enabled "
                    "in the current Auto Engine build."
                ),
                target=target_summary,
            )

        steps = [
            DeploymentStep(
                step_id="DEP-001",
                name="Validate authorization",
                status="simulated",
                details="Deployment authorization confirmed for this project.",
            ),
        ]
        if target is not None:
            steps.append(
                DeploymentStep(
                    step_id="DEP-002",
                    name="Validate client-owned destination",
                    status="validated",
                    details="The declared destination passed client ownership and control checks.",
                )
            )
        offset = 1 if target is not None else 0
        steps.extend(
            [
                DeploymentStep(
                    step_id=f"DEP-{2 + offset:03d}",
                    name="Validate deployment configuration",
                    status="simulated",
                    details="Deployment configuration would be validated.",
                ),
                DeploymentStep(
                    step_id=f"DEP-{3 + offset:03d}",
                    name="Prepare deployment artifacts",
                    status="simulated",
                    details="Required deployment artifacts would be prepared.",
                ),
                DeploymentStep(
                    step_id=f"DEP-{4 + offset:03d}",
                    name="Deploy application",
                    status="simulated",
                    details="No provider connection or production change was made.",
                ),
                DeploymentStep(
                    step_id=f"DEP-{5 + offset:03d}",
                    name="Verify deployment",
                    status="simulated",
                    details="Post-deployment health checks were not executed.",
                ),
            ]
        )

        return DeploymentResult(
            project_id=project.project_id,
            success=True,
            status="SIMULATED_SUCCESS",
            mode="dry_run",
            steps=steps,
            message=(
                "Deployment simulation completed. "
                "No production changes were made and no client product was deployed."
            ),
            target=target_summary,
        )


deployment_executor = DeploymentExecutor()
