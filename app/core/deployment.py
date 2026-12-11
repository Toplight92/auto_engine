"""Safe deployment executor for the Auto Engine pipeline.

Dry-run remains the default. Production dispatch is opt-in through an
injected provider adapter and an exact, project-scoped execution approval.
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
from app.core.railway_deployment import DeploymentExecutionApproval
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
    provider: Optional[str] = None
    provider_project_id: Optional[str] = None
    environment_id: Optional[str] = None
    deployment_id: Optional[str] = None
    rollback_deployment_id: Optional[str] = None
    triggered_at: Optional[str] = None
    provider_status: Optional[str] = None
    health_verified: Optional[bool] = None


class DeploymentExecutor:
    """Execute deployment plans safely in dry-run mode."""

    name = "deployment"

    def __init__(
        self,
        state: Optional[EngineState] = None,
        dry_run: bool = True,
        railway_adapter: Optional[Any] = None,
    ) -> None:
        self.state = state or engine_state
        self.dry_run = dry_run
        self.railway_adapter = railway_adapter

    def verify_deployment(self, result: DeploymentResult) -> DeploymentResult:
        """Read back Railway status without treating a trigger as a healthy release."""

        if (
            result.provider != "railway"
            or result.status != "DEPLOYMENT_TRIGGERED"
            or not result.deployment_id
            or self.railway_adapter is None
        ):
            return result
        try:
            provider_status = self.railway_adapter.get_deployment_status(
                result.deployment_id
            )
        except Exception:
            result.success = False
            result.status = "VERIFICATION_UNAVAILABLE"
            result.health_verified = False
            result.error = "Railway deployment status could not be verified."
            result.message = "The deployment was triggered, but its current provider status could not be verified."
            return result

        result.provider_status = provider_status.status
        result.health_verified = provider_status.healthy
        if provider_status.healthy:
            result.success = True
            result.status = "DEPLOYMENT_HEALTHY"
            result.message = "Railway reports the deployment as successful. Client acceptance, handover, and independence are still separate gates."
            step_status = "passed"
            details = "Railway reports SUCCESS for the triggered deployment."
        elif provider_status.failed:
            result.success = False
            result.status = "DEPLOYMENT_FAILED"
            result.error = f"Railway deployment reached {provider_status.status}."
            result.message = "Railway reports that the deployment failed or crashed. Handover is blocked."
            step_status = "failed"
            details = f"Railway reports {provider_status.status}."
        else:
            result.success = False
            result.status = "DEPLOYMENT_PENDING"
            result.message = f"Railway deployment is still in state {provider_status.status}. Health is not yet verified."
            step_status = "pending"
            details = f"Railway reports {provider_status.status}; check again later."
        result.steps.append(
            DeploymentStep(
                step_id="RAILWAY-VERIFY-001",
                name="Verify Railway deployment status",
                status=step_status,
                details=details,
            )
        )
        return result

    def execute(
        self,
        project: Project,
        authorization: DeploymentAuthorizationResult,
        target: Optional[DeploymentTarget] = None,
        execution_approval: Optional[DeploymentExecutionApproval] = None,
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
            if target is None or target.provider.strip().casefold() != "railway":
                return DeploymentResult(
                    project_id=project.project_id,
                    success=False,
                    status="DISABLED",
                    mode="production",
                    error="No production adapter is available for this target.",
                    message="Production deployment was blocked. Only an explicitly configured Railway adapter is currently supported.",
                    target=target_summary,
                )
            if self.railway_adapter is None:
                return DeploymentResult(
                    project_id=project.project_id,
                    success=False,
                    status="DISABLED",
                    mode="production",
                    error="Railway deployment adapter is not configured.",
                    message="Production deployment was blocked because no Railway adapter with a client-scoped credential transport is configured.",
                    target=target_summary,
                )
            if not target.provider_project_id or not target.environment_id:
                return DeploymentResult(
                    project_id=project.project_id,
                    success=False,
                    status="TARGET_REJECTED",
                    mode="production",
                    error="Railway project and environment identifiers are required.",
                    message="Production deployment was blocked because the Railway project and environment could not be identified.",
                    target=target_summary,
                )
            try:
                provider_result = self.railway_adapter.deploy(
                    project_id=target.provider_project_id,
                    service_id=target.target_id,
                    environment_id=target.environment_id,
                    client_control_verified=target.control_verified,
                    approval=execution_approval,
                )
            except Exception:
                return DeploymentResult(
                    project_id=project.project_id,
                    success=False,
                    status="PROVIDER_ERROR",
                    mode="production",
                    error="Railway deployment adapter failed; provider details were withheld.",
                    message="Railway deployment could not be confirmed. No successful deployment is being reported.",
                    target=target_summary,
                    provider="railway",
                    provider_project_id=target.provider_project_id,
                    environment_id=target.environment_id,
                )
            target_summary.update({
                "provider_project_id": target.provider_project_id,
                "environment_id": target.environment_id,
            })
            provider_steps = [
                DeploymentStep(
                    step_id=f"RAILWAY-{index + 1:03d}",
                    name="Railway preflight",
                    status="passed",
                    details=check,
                )
                for index, check in enumerate(provider_result.checks)
            ]
            provider_steps.extend(
                DeploymentStep(
                    step_id=f"RAILWAY-ERR-{index + 1:03d}",
                    name="Railway deployment check",
                    status="failed",
                    details=error,
                )
                for index, error in enumerate(provider_result.errors)
            )
            return DeploymentResult(
                project_id=project.project_id,
                success=provider_result.success,
                status=provider_result.status,
                mode="production",
                steps=provider_steps,
                error="; ".join(provider_result.errors) or None,
                message=provider_result.message,
                target=target_summary,
                provider="railway",
                provider_project_id=provider_result.project_id,
                environment_id=provider_result.environment_id,
                deployment_id=provider_result.deployment_id,
                rollback_deployment_id=provider_result.rollback_deployment_id,
                triggered_at=provider_result.triggered_at,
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
