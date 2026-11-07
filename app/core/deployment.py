"""Safe deployment executor for the Auto Engine pipeline.

This module currently supports DRY-RUN deployment only.
It performs no real production deployment actions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.deployment_authorization import DeploymentAuthorizationResult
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
    ) -> DeploymentResult:
        """Execute a deployment attempt.

        Real production deployment is intentionally disabled.
        """

        self.state.set_agent(self.name)
        self.state.set_action("deployment_execution_attempt")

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
            )

        steps = [
            DeploymentStep(
                step_id="DEP-001",
                name="Validate authorization",
                status="simulated",
                details="Deployment authorization confirmed.",
            ),
            DeploymentStep(
                step_id="DEP-002",
                name="Validate deployment configuration",
                status="simulated",
                details="Deployment configuration would be validated.",
            ),
            DeploymentStep(
                step_id="DEP-003",
                name="Prepare deployment artifacts",
                status="simulated",
                details="Required deployment artifacts would be prepared.",
            ),
            DeploymentStep(
                step_id="DEP-004",
                name="Deploy application",
                status="simulated",
                details="Application deployment would be executed here.",
            ),
            DeploymentStep(
                step_id="DEP-005",
                name="Verify deployment",
                status="simulated",
                details="Post-deployment health checks would be performed.",
            ),
        ]

        return DeploymentResult(
            project_id=project.project_id,
            success=True,
            status="SIMULATED_SUCCESS",
            mode="dry_run",
            steps=steps,
            message=(
                "Deployment simulation completed successfully. "
                "No production changes were made."
            ),
        )


deployment_executor = DeploymentExecutor()
