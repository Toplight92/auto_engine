"""Capability evaluation and upgrade validation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

from app.upgrade.researcher import CapabilityDiscovery


@dataclass
class UpgradeEvaluation:
    """Evaluation of a proposed capability upgrade."""

    capability: str
    solution_name: str
    compatible: bool
    security_acceptable: bool
    testable: bool
    risk_level: str
    recommended_action: str
    reasons: List[str] = field(default_factory=list)
    required_approvals: List[str] = field(default_factory=list)

    @property
    def approved(self) -> bool:
        """Return whether the proposed upgrade is safe for automatic progression."""

        return (
            self.compatible
            and self.security_acceptable
            and self.testable
            and self.risk_level == "low"
            and self.recommended_action == "approve"
        )


class UpgradeLab:
    """Evaluate discovered solutions before they become engine capabilities."""

    name = "upgrade_lab"

    def evaluate(
        self,
        discovery: CapabilityDiscovery,
    ) -> UpgradeEvaluation:
        """Evaluate one discovered capability solution."""

        reasons: List[str] = []
        required_approvals: List[str] = []

        compatible = bool(discovery.capabilities)

        if compatible:
            reasons.append("Discovery declares at least one capability.")
        else:
            reasons.append("Discovery does not declare a usable capability.")

        security_metadata_declared = bool(
            discovery.security_considerations
        )
        security_acceptable = (
            security_metadata_declared
            and discovery.security_metadata_verified
        )

        if security_metadata_declared and discovery.security_metadata_verified:
            reasons.append(
                "Security metadata is present and independently verified."
            )
        elif security_metadata_declared:
            reasons.append(
                "Security metadata is declared by research but has not "
                "been independently verified."
            )
        else:
            reasons.append("Security considerations are missing.")

        integration_declared = bool(discovery.integration_methods)
        testable = (
            integration_declared
            and discovery.integration_method_verified
        )

        if integration_declared and discovery.integration_method_verified:
            reasons.append(
                "Integration method is present and independently verified."
            )
        elif integration_declared:
            reasons.append(
                "Integration method is declared by research but has not "
                "been independently verified."
            )
        else:
            reasons.append("No integration method is defined.")

        provenance_verified = discovery.provenance_verified
        if provenance_verified:
            reasons.append("Solution provenance is independently verified.")
        else:
            reasons.append(
                "Solution provenance has not been independently verified."
            )

        provider_verified = (
            not discovery.requires_external_service
            or discovery.provider_identity_verified
        )

        if discovery.requires_external_service:
            if provider_verified:
                reasons.append("External provider identity is verified.")
            else:
                reasons.append(
                    "External provider identity has not been independently verified."
                )

        official_platform_metadata = (
            discovery.solution_type == "external_platform"
            and bool(discovery.description)
            and bool(discovery.integration_methods)
            and bool(discovery.security_considerations)
            and provenance_verified
            and security_acceptable
            and testable
            and provider_verified
        )

        if discovery.solution_type == "external_platform":
            if official_platform_metadata:
                reasons.append(
                    "Official platform integration contains required "
                    "description, integration, and security metadata."
                )
            else:
                reasons.append(
                    "Official platform integration is missing required metadata."
                )

        if discovery.solution_type == "internal":
            risk_level = "medium"
            required_approvals.append(
                "Engineering review required before activation."
            )
            recommended_action = "review"

        elif discovery.solution_type == "external_api":
            risk_level = "low"
            required_approvals.append(
                "Provider and credential verification required."
            )
            recommended_action = "approve"

        elif discovery.solution_type == "external_platform":
            risk_level = "low"
            required_approvals.append(
                "Verify official platform identity and authorized integration method."
            )
            required_approvals.append(
                "Verify credentials, permissions, and workspace authorization."
            )
            recommended_action = "approve"

        else:
            risk_level = "high"
            required_approvals.append(
                "Human security review required."
            )
            recommended_action = "review"

        if (
            not compatible
            or not security_acceptable
            or not testable
            or not provenance_verified
            or not provider_verified
        ):
            recommended_action = "review"
            required_approvals.append(
                "Independent verification evidence is required before automatic approval."
            )

        if (
            discovery.solution_type == "external_platform"
            and not official_platform_metadata
        ):
            recommended_action = "reject"

        return UpgradeEvaluation(
            capability=(
                discovery.capabilities[0]
                if discovery.capabilities
                else ""
            ),
            solution_name=discovery.name,
            compatible=compatible,
            security_acceptable=security_acceptable,
            testable=testable,
            risk_level=risk_level,
            recommended_action=recommended_action,
            reasons=reasons,
            required_approvals=required_approvals,
        )


upgrade_lab = UpgradeLab()
