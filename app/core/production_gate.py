"""Production readiness gate for Auto Engine.

This module evaluates whether a project is ready for production deployment.
It does not perform deployment actions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List, Optional

from app.agents.delivery import DeliveryPackage
from app.core.state import EngineState, engine_state


@dataclass
class ReadinessCheck:
    """One production-readiness check."""

    check_id: str
    name: str
    passed: bool
    blocking: bool
    details: str


@dataclass
class ProductionReadinessResult:
    """Result of the production-readiness evaluation."""

    project_id: str
    ready: bool
    status: str
    checks: List[ReadinessCheck] = field(default_factory=list)
    passed_checks: List[str] = field(default_factory=list)
    failed_checks: List[str] = field(default_factory=list)
    blocking_reasons: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    recommendation: str = ""


class ProductionReadinessGate:
    """Evaluate whether a delivery package may proceed to production."""

    name = "production_readiness_gate"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def evaluate(
        self,
        delivery_package: DeliveryPackage,
        capability_audit: Any = None,
    ) -> ProductionReadinessResult:
        """Evaluate production readiness without performing deployment."""

        checks = [
            ReadinessCheck(
                check_id="PR-001",
                name="Engineering artifacts complete",
                passed=bool(delivery_package.completed_artifacts),
                blocking=True,
                details="Required engineering artifacts must exist before production.",
            ),
            ReadinessCheck(
                check_id="PR-002",
                name="QA validation passed",
                passed=(
                    "qa_plan" in delivery_package.completed_artifacts
                    and delivery_package.deployment_readiness.get(
                        "qa_validation", False
                    )
                ),
                blocking=True,
                details=(
                    "QA planning must exist and QA validation must be "
                    "explicitly recorded as passed."
                ),
            ),
            ReadinessCheck(
                check_id="PR-003",
                name="Client acceptance",
                passed=delivery_package.deployment_readiness.get(
                    "client_acceptance", False
                ),
                blocking=True,
                details="Final client acceptance must be recorded.",
            ),
            ReadinessCheck(
                check_id="PR-004",
                name="Production provider configuration",
                passed=delivery_package.deployment_readiness.get(
                    "provider_configuration", False
                ),
                blocking=True,
                details="External providers and integrations must be configured.",
            ),
            ReadinessCheck(
                check_id="PR-005",
                name="Secure production credentials",
                passed=delivery_package.deployment_readiness.get(
                    "secure_credentials", False
                ),
                blocking=True,
                details="Production credentials must be supplied securely.",
            ),
            ReadinessCheck(
                check_id="PR-006",
                name="Monitoring and logging",
                passed=delivery_package.deployment_readiness.get(
                    "monitoring_logging", False
                ),
                blocking=True,
                details="Production monitoring and logging must be enabled.",
            ),
            ReadinessCheck(
                check_id="PR-007",
                name="Delivery package status",
                passed=delivery_package.status == "ready_for_final_review",
                blocking=False,
                details="Delivery package must have reached final review.",
            ),
        ]

        if capability_audit is not None:
            production_complete = bool(
                getattr(capability_audit, "production_complete", False)
            )
            missing_capabilities = list(
                getattr(
                    capability_audit,
                    "production_missing_capabilities",
                    [],
                )
            )
            checks.append(
                ReadinessCheck(
                    check_id="PR-008",
                    name="Required capabilities production-ready",
                    passed=production_complete,
                    blocking=True,
                    details=(
                        "Required capabilities are not production-ready: "
                        + ", ".join(missing_capabilities)
                        if missing_capabilities
                        else (
                            "Every required capability must be explicitly "
                            "verified as production-ready."
                        )
                    ),
                )
            )

        passed_checks = [
            check.name
            for check in checks
            if check.passed
        ]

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

        warnings = [
            "Production deployment must remain disabled until all blocking checks pass."
        ]

        ready = not blocking_reasons

        if ready:
            status = "READY_FOR_PRODUCTION"
            recommendation = (
                "All blocking production-readiness checks have passed. "
                "The project may proceed to the authorized deployment stage."
            )
        else:
            status = "BLOCKED"
            recommendation = (
                "Do not deploy. Resolve all blocking production-readiness "
                "checks before production deployment."
            )

        result = ProductionReadinessResult(
            project_id=delivery_package.project_id,
            ready=ready,
            status=status,
            checks=checks,
            passed_checks=passed_checks,
            failed_checks=failed_checks,
            blocking_reasons=blocking_reasons,
            warnings=warnings,
            recommendation=recommendation,
        )

        self.state.set_agent(self.name)
        self.state.set_action("production_readiness_evaluation")

        return result


production_readiness_gate = ProductionReadinessGate()
