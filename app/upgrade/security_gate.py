"""Automated security gate for Auto Engine capability upgrades."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from app.upgrade.researcher import CapabilityDiscovery
from app.upgrade.upgrade_lab import UpgradeEvaluation


@dataclass
class SecurityCheck:
    """Result of one automated security check."""

    name: str
    passed: bool
    reason: str


@dataclass
class SecurityGateResult:
    """Final automated security decision."""

    solution_name: str
    capability: str
    risk_level: str
    checks: List[SecurityCheck] = field(default_factory=list)
    approved: bool = False
    quarantined: bool = False
    decision: str = "reject"
    reasons: List[str] = field(default_factory=list)

    @property
    def passed_checks(self) -> int:
        return sum(check.passed for check in self.checks)

    @property
    def failed_checks(self) -> int:
        return sum(not check.passed for check in self.checks)


class AutomatedUpgradeGate:
    """Automatically verify proposed capability upgrades."""

    name = "automated_upgrade_security_gate"

    # Capabilities that should never be automatically activated.
    DANGEROUS_CAPABILITIES = {
        "arbitrary_shell_execution",
        "privilege_escalation",
        "credential_extraction",
        "security_bypass",
        "unrestricted_filesystem",
        "unrestricted_network",
    }

    # Solution types that require substantially stronger verification.
    RESTRICTED_SOLUTION_TYPES = {
        "internal",
        "package",
        "executable",
        "plugin",
    }

    def evaluate(
        self,
        discovery: CapabilityDiscovery,
        evaluation: UpgradeEvaluation,
    ) -> SecurityGateResult:
        """Run deterministic automated security checks.

        This gate does not execute downloaded code and does not install
        packages. It evaluates the proposed upgrade metadata and applies
        conservative security policy.
        """

        capability = (
            discovery.capabilities[0].strip().lower()
            if discovery.capabilities
            else ""
        )

        result = SecurityGateResult(
            solution_name=discovery.name,
            capability=capability,
            risk_level=evaluation.risk_level,
        )

        self._check_capability(result, capability)
        self._check_provenance(result, discovery)
        self._check_security_metadata(result, discovery)
        self._check_integration_methods(result, discovery)
        self._check_evaluation(result, evaluation)
        self._check_external_service(result, discovery)
        self._check_restricted_solution(result, discovery)

        result.approved = (
            all(check.passed for check in result.checks)
            and result.risk_level == "low"
        )

        if result.approved:
            result.decision = "auto_approve"
            result.quarantined = False
            result.reasons.append(
                "All automated security checks passed."
            )
        else:
            result.decision = "quarantine"
            result.quarantined = True
            result.reasons.append(
                "Upgrade failed one or more automated security checks."
            )

        return result

    @staticmethod
    def _add_check(
        result: SecurityGateResult,
        name: str,
        passed: bool,
        reason: str,
    ) -> None:
        result.checks.append(
            SecurityCheck(
                name=name,
                passed=passed,
                reason=reason,
            )
        )

    def _check_capability(
        self,
        result: SecurityGateResult,
        capability: str,
    ) -> None:
        passed = bool(capability) and capability not in self.DANGEROUS_CAPABILITIES

        self._add_check(
            result,
            "capability_policy",
            passed,
            (
                "Capability is within the automatic-approval policy."
                if passed
                else "Capability is prohibited from automatic activation."
            ),
        )

    def _check_provenance(
        self,
        result: SecurityGateResult,
        discovery: CapabilityDiscovery,
    ) -> None:
        declared = bool(discovery.name.strip())
        passed = declared and discovery.provenance_verified

        self._add_check(
            result,
            "solution_identity",
            passed,
            (
                "Solution identity and provenance were independently verified."
                if passed
                else (
                    "Solution identity is missing."
                    if not declared
                    else "Solution provenance has not been independently verified."
                )
            ),
        )

    def _check_security_metadata(
        self,
        result: SecurityGateResult,
        discovery: CapabilityDiscovery,
    ) -> None:
        declared = bool(discovery.security_considerations)
        passed = declared and discovery.security_metadata_verified

        self._add_check(
            result,
            "security_metadata",
            passed,
            (
                "Security considerations are independently verified."
                if passed
                else (
                    "Security considerations are missing."
                    if not declared
                    else "Security considerations were declared by research but have not been independently verified."
                )
            ),
        )

    def _check_integration_methods(
        self,
        result: SecurityGateResult,
        discovery: CapabilityDiscovery,
    ) -> None:
        declared = bool(discovery.integration_methods)
        passed = declared and discovery.integration_method_verified

        self._add_check(
            result,
            "integration_definition",
            passed,
            (
                "Integration methods are independently verified."
                if passed
                else (
                    "No integration method is defined."
                    if not declared
                    else "Integration methods were declared by research but have not been independently verified."
                )
            ),
        )

    def _check_evaluation(
        self,
        result: SecurityGateResult,
        evaluation: UpgradeEvaluation,
    ) -> None:
        passed = (
            evaluation.compatible
            and evaluation.security_acceptable
            and evaluation.testable
        )

        self._add_check(
            result,
            "upgrade_lab_validation",
            passed,
            (
                "Upgrade Lab compatibility, security, and testability checks passed."
                if passed
                else "Upgrade Lab validation failed."
            ),
        )

    def _check_external_service(
        self,
        result: SecurityGateResult,
        discovery: CapabilityDiscovery,
    ) -> None:
        if not discovery.requires_external_service:
            self._add_check(
                result,
                "external_service_policy",
                True,
                "Solution does not require an external service.",
            )
            return

        if not discovery.provider_identity_verified:
            self._add_check(
                result,
                "external_service_policy",
                False,
                "External provider identity has not been independently verified.",
            )
            return

        methods = {
            method.strip().lower()
            for method in discovery.integration_methods
        }

        safe_methods = {
            "http api",
            "oauth/api key",
            "webhook",
            "oauth 2.0",
            "sso",
            "figma rest api",
            "coohom open api",
            "project api",
            "autodesk platform services",
            "autocad apis",
            "revit apis",
            "official api",
            "design-platform api",
            "platform integration",
            "authorized workspace integration",
            "authorized coohom integration/plugin",
            "authorized integration/import/export",
            "supported project import/export",
            "supported scripts/automation",
            "supported browser/application automation",
            "supported scripting",
            "project/file import/export",
            "file import/export",
            "import/export",
            "plugin/add-on",
            "plugin",
            "application add-ins",
            "mcp/integration layer where officially supported",
        }

        normalized_methods = {
            method.strip().lower()
            for method in discovery.integration_methods
        }

        passed = bool(normalized_methods.intersection(safe_methods))

        self._add_check(
            result,
            "external_service_policy",
            passed,
            (
                "External service uses a recognized controlled integration method."
                if passed
                else "External service integration method is not recognized."
            ),
        )

    def _check_restricted_solution(
        self,
        result: SecurityGateResult,
        discovery: CapabilityDiscovery,
    ) -> None:
        if discovery.solution_type not in self.RESTRICTED_SOLUTION_TYPES:
            self._add_check(
                result,
                "execution_policy",
                True,
                "Solution type does not require restricted execution policy.",
            )
            return

        self._add_check(
            result,
            "execution_policy",
            False,
            (
                "Solution requires restricted execution and cannot be "
                "automatically activated by this gate."
            ),
        )


automated_upgrade_gate = AutomatedUpgradeGate()
