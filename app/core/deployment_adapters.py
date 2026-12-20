"""Provider deployment adapter contracts and non-executing plans.

Adapters describe provider-specific deployment requirements. They do not
perform network calls, provision resources, read credentials, or deploy.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Protocol

from app.core.deployment_target import (
    DeploymentTarget,
    DeploymentTargetValidation,
)


@dataclass(frozen=True)
class DeploymentPlan:
    """Provider-specific plan; never evidence that deployment occurred."""

    provider: str
    target_id: str
    status: str
    operations: List[str] = field(default_factory=list)
    required_inputs: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    executable: bool = False


class DeploymentAdapter(Protocol):
    """Interface implemented by provider-specific deployment adapters."""

    provider: str

    def create_plan(
        self,
        target: DeploymentTarget,
        validation: DeploymentTargetValidation,
    ) -> DeploymentPlan:
        """Create a safe deployment plan without executing it."""


class RailwayDeploymentAdapter:
    """Plan Railway website/application deployments without executing them."""

    provider = "railway"
    supported_target_types = frozenset({"website", "application"})

    def create_plan(
        self,
        target: DeploymentTarget,
        validation: DeploymentTargetValidation,
    ) -> DeploymentPlan:
        if target.provider.strip().casefold() != self.provider:
            return DeploymentPlan(
                provider=self.provider,
                target_id=target.target_id,
                status="UNSUPPORTED_PROVIDER",
                warnings=["This adapter only supports Railway targets."],
            )

        if target.target_type not in self.supported_target_types:
            return DeploymentPlan(
                provider=self.provider,
                target_id=target.target_id,
                status="UNSUPPORTED_TARGET_TYPE",
                warnings=[
                    "Railway adapter currently plans website and application targets only."
                ],
            )

        if not validation.valid:
            return DeploymentPlan(
                provider=self.provider,
                target_id=target.target_id,
                status="TARGET_REJECTED",
                warnings=list(validation.errors),
            )

        return DeploymentPlan(
            provider=self.provider,
            target_id=target.target_id,
            status="CONFIGURATION_REQUIRED",
            operations=[
                "Confirm the client-owned Railway project and service.",
                "Connect the client's approved source repository and branch.",
                "Configure build, start, environment, and health-check settings.",
                "Review rollback strategy and deployment health criteria.",
            ],
            required_inputs=[
                "Client-confirmed Railway project and service identifiers",
                "Client-approved source repository and branch",
                "Build and start commands or an approved Dockerfile",
                "Health-check path and expected readiness behavior",
                "Client-authorized secret references configured through a secure provider flow",
                "Documented rollback target and approval",
            ],
            warnings=[
                "Planning only: no Railway API calls or provider changes were made.",
                "Credentials and secret values must never be stored in this plan.",
                "Production execution remains disabled pending authorization and safety controls.",
            ],
            executable=False,
        )


class DeploymentAdapterRegistry:
    """Resolve explicitly registered provider adapters."""

    def __init__(self, adapters: Optional[List[DeploymentAdapter]] = None) -> None:
        self._adapters: Dict[str, DeploymentAdapter] = {}
        for adapter in adapters or []:
            self.register(adapter)

    def register(self, adapter: DeploymentAdapter) -> None:
        key = adapter.provider.strip().casefold()
        if not key:
            raise ValueError("Deployment adapter provider cannot be empty.")
        if key in self._adapters:
            raise ValueError(f"Deployment adapter already registered: {key}")
        self._adapters[key] = adapter

    def get(self, provider: str) -> Optional[DeploymentAdapter]:
        return self._adapters.get(provider.strip().casefold())


deployment_adapters = DeploymentAdapterRegistry(
    adapters=[RailwayDeploymentAdapter()]
)
