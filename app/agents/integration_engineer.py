"""Integration engineering agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.agents.architect import ArchitecturePlan
from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class IntegrationSpec:
    """Specification for one external system integration."""

    system: str
    integration_type: str
    purpose: str
    authentication: str
    data_format: str = "JSON"
    data_mapping: List[str] = field(default_factory=list)
    error_handling: List[str] = field(default_factory=list)
    security_requirements: List[str] = field(default_factory=list)


@dataclass
class IntegrationPlan:
    """Structured integration plan for an automation project."""

    integrations: List[IntegrationSpec] = field(default_factory=list)
    data_flow: List[str] = field(default_factory=list)
    global_security_requirements: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)


class IntegrationEngineerAgent:
    """Design secure integrations between Auto Engine and external systems."""

    name = "integration_engineer"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def design(
        self,
        request: ClientRequest,
        architecture: ArchitecturePlan,
    ) -> IntegrationPlan:
        """Create an integration plan from the architecture."""

        integrations: List[IntegrationSpec] = []

        for system in architecture.integrations:
            system_lower = system.lower()

            if "crm" in system_lower:
                integration_type = "api"
                authentication = "API key or OAuth, depending on provider"
                purpose = "Create, update, and retrieve customer or lead records."

            elif "database" in system_lower:
                integration_type = "database"
                authentication = "Secure database credentials or managed identity"
                purpose = "Store and retrieve structured automation data."

            elif "webhook" in system_lower:
                integration_type = "webhook"
                authentication = "Webhook signature or secure token"
                purpose = "Receive event-driven data from an external system."

            elif "api" in system_lower:
                integration_type = "api"
                authentication = "API key or OAuth"
                purpose = "Exchange structured data with an external API."

            else:
                integration_type = "external_service"
                authentication = "Provider-specific secure authentication"
                purpose = "Exchange required project data with the external service."

            integrations.append(
                IntegrationSpec(
                    system=system,
                    integration_type=integration_type,
                    purpose=purpose,
                    authentication=authentication,
                    data_mapping=[
                        "Map source fields to destination fields.",
                        "Validate required fields before transmission.",
                        "Preserve consistent data types.",
                    ],
                    error_handling=[
                        "Validate request and response data.",
                        "Log integration failures.",
                        "Retry recoverable failures where safe.",
                        "Escalate persistent failures.",
                    ],
                    security_requirements=[
                        "Never expose credentials in logs or client-facing output.",
                        "Use HTTPS for network communication.",
                        "Apply least-privilege permissions.",
                    ],
                )
            )

        data_flow = [
            "Source application → Auto Engine integration layer",
            "Validate and normalize incoming data",
            "Map fields to destination schema",
            "Authenticate securely",
            "Send or retrieve structured data",
            "Validate the external response",
            "Record the integration result",
        ]

        global_security_requirements = [
            "Store secrets outside source code.",
            "Never hard-code API keys, passwords, or OAuth tokens.",
            "Use environment variables or a secure secret manager.",
            "Use HTTPS for external network communication.",
            "Restrict credentials to the minimum required permissions.",
            "Do not expose sensitive values in logs.",
        ]

        assumptions = [
            "Specific providers will be confirmed during requirements discovery.",
            "Required credentials will be supplied securely by the project owner/client.",
            "Provider-specific API limits and authentication requirements must be verified before implementation.",
        ]

        plan = IntegrationPlan(
            integrations=integrations,
            data_flow=data_flow,
            global_security_requirements=global_security_requirements,
            assumptions=assumptions,
        )

        self.state.set_agent(self.name)
        self.state.set_action("integration_design")

        return plan


integration_engineer_agent = IntegrationEngineerAgent()
