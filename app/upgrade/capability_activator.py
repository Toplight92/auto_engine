"""Controlled bridge from verified upgrades to the Auto Engine tool registry."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from app.tools.registry import ToolDefinition, ToolRegistry, tool_registry
from app.upgrade.security_gate import SecurityGateResult


@dataclass
class CapabilityActivationResult:
    """Result of registering a security-verified capability."""

    capability: str
    tool_name: str
    registered: bool
    enabled: bool
    implementation_ready: bool
    message: str


class CapabilityActivator:
    """Register verified capability proposals without activating executable code."""

    name = "capability_activator"

    def __init__(self, registry: Optional[ToolRegistry] = None) -> None:
        self.registry = registry or tool_registry

    def activate(
        self,
        capability: str,
        solution_name: str,
        *,
        version: str = "0.1.0",
        security_result: SecurityGateResult | None = None,
    ) -> CapabilityActivationResult:
        """Register a verified proposal in a disabled, approval-gated state.

        Automated security verification is not human approval. This method
        does not install packages, contact providers, execute code, or attach
        an executable implementation; it therefore never enables the tool.
        """

        normalized_capability = capability.strip().lower()
        normalized_solution = solution_name.strip()

        if not normalized_capability:
            raise ValueError("Capability cannot be empty.")

        if not normalized_solution:
            raise ValueError("Solution name cannot be empty.")

        if security_result is None:
            raise PermissionError(
                "Approved SecurityGateResult is required before capability registration."
            )

        if not isinstance(security_result, SecurityGateResult):
            raise TypeError(
                "security_result must be a SecurityGateResult."
            )

        if not security_result.approved:
            raise PermissionError(
                "Capability registration requires an approved security result."
            )

        if security_result.decision != "auto_approve":
            raise PermissionError(
                "Capability registration requires an auto-approved security result."
            )

        if security_result.capability != normalized_capability:
            raise PermissionError(
                "Security result capability does not match the requested capability."
            )

        if security_result.solution_name.strip() != normalized_solution:
            raise PermissionError(
                "Security result solution does not match the requested solution."
            )

        if security_result.risk_level.strip().lower() != "low":
            raise PermissionError(
                "Only low-risk security-approved capabilities may be registered."
            )

        if any(not check.passed for check in security_result.checks):
            raise PermissionError(
                "Capability registration requires all security checks to pass."
            )

        tool_name = f"{normalized_capability}_platform"

        existing = self.registry.get(tool_name)

        if existing is None:
            tool = ToolDefinition(
                name=tool_name,
                description=(
                    f"Security-verified platform capability for "
                    f"{normalized_capability}."
                ),
                category="platform",
                capabilities=[normalized_capability],
                permissions=[
                    "authorized_external_service",
                ],
                enabled=False,
                requires_approval=True,
                metadata={
                    "solution": normalized_solution,
                    "version": version,
                    "activation_status": "pending_human_approval",
                    "implementation_status": "not_registered",
                },
            )
            self.registry.register(tool)
        else:
            existing.capabilities = list(
                dict.fromkeys(
                    [*existing.capabilities, normalized_capability]
                )
            )
            existing.metadata.update(
                {
                    "solution": normalized_solution,
                    "version": version,
                    "activation_status": "pending_human_approval",
                    "implementation_status": "not_registered",
                }
            )
            existing.enabled = False
            existing.requires_approval = True

        return CapabilityActivationResult(
            capability=normalized_capability,
            tool_name=tool_name,
            registered=True,
            enabled=False,
            implementation_ready=False,
            message=(
                f"Capability '{normalized_capability}' was registered as "
                f"'{tool_name}' in a disabled, approval-gated state. No executable implementation is attached."
            ),
        )


capability_activator = CapabilityActivator()
