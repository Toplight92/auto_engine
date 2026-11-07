"""Deployment authorization gate for the Auto Engine pipeline.

This module determines whether a project is authorized to proceed to
production deployment. It does not perform any deployment actions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.models import Project
from app.core.production_gate import ProductionReadinessResult
from app.core.state import EngineState, engine_state


@dataclass
class AuthorizationCheck:
    """Individual deployment authorization check."""

    check_id: str
    name: str
    passed: bool
    blocking: bool
    details: str


@dataclass
class DeploymentAuthorizationResult:
    """Structured deployment authorization decision."""

    project_id: str
    authorized: bool
    status: str
    checks: List[AuthorizationCheck] = field(default_factory=list)
    failed_checks: List[str] = field(default_factory=list)
    blocking_reasons: List[str] = field(default_factory=list)
    recommendation: str = ""


class DeploymentAuthorizationGate:
    """Determine whether a project may proceed to deployment."""

    name = "deployment_authorization"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def evaluate(
        self,
        project: Project,
        production_readiness: ProductionReadinessResult,
    ) -> DeploymentAuthorizationResult:
        """Evaluate deployment authorization without performing deployment."""

        checks: List[AuthorizationCheck] = []

        readiness_passed = production_readiness.ready

        checks.append(
            AuthorizationCheck(
                check_id="DA-001",
                name="Production readiness",
                passed=readiness_passed,
                blocking=True,
                details=(
                    "Production readiness must be confirmed before deployment."
                ),
            )
        )

        client_approval = any(
            isinstance(approval, dict)
            and approval.get("type") == "deployment"
            and approval.get("status") == "approved"
            and isinstance(approval.get("approved_by"), str)
            and bool(approval.get("approved_by").strip())
            for approval in project.approvals
        )

        checks.append(
            AuthorizationCheck(
                check_id="DA-002",
                name="Required approval recorded",
                passed=client_approval,
                blocking=True,
                details=(
                    "A required project approval must be recorded "
                    "before deployment."
                ),
            )
        )

        failed_checks = [
            check.name
            for check in checks
            if not check.passed
        ]

        blocking_reasons = [
            check.details
            for check in checks
            if not check.passed and check.blocking
        ]

        authorized = not blocking_reasons

        if authorized:
            status = "AUTHORIZED"
            recommendation = (
                "Deployment is authorized. Proceed only through the "
                "approved deployment execution process."
            )
        else:
            status = "DENIED"
            recommendation = (
                "Do not deploy. Resolve all blocking authorization "
                "requirements before deployment."
            )

        result = DeploymentAuthorizationResult(
            project_id=project.project_id,
            authorized=authorized,
            status=status,
            checks=checks,
            failed_checks=failed_checks,
            blocking_reasons=blocking_reasons,
            recommendation=recommendation,
        )

        self.state.set_agent(self.name)
        self.state.set_action("deployment_authorization_evaluation")

        return result


deployment_authorization_gate = DeploymentAuthorizationGate()
