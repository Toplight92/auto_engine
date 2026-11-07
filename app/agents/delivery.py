"""Delivery agent for the Auto Engine pipeline.

This module prepares a project for final handover or deployment.
It does not perform real production deployment actions.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class DeliveryPackage:
    """Structured final delivery package."""

    project_id: str
    client_name: str
    status: str
    completed_artifacts: List[str] = field(default_factory=list)
    delivery_checklist: List[str] = field(default_factory=list)
    deployment_requirements: List[str] = field(default_factory=list)
    client_handover_items: List[str] = field(default_factory=list)
    outstanding_items: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    production_ready: bool = False
    deployment_readiness: dict = field(default_factory=dict)


class DeliveryAgent:
    """Prepare completed projects for final delivery or deployment."""

    name = "delivery"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def prepare(
        self,
        request: ClientRequest,
        project_id: str,
    ) -> DeliveryPackage:
        """Prepare a structured delivery package."""

        project = self.state.get_project()

        client_name = (
            project.client_name
            if project is not None
            else request.client_name or "Unknown Client"
        )

        completed_artifacts = [
            "request",
            "requirements",
            "classification",
            "architecture",
            "workflow",
            "integration_plan",
            "qa_plan",
            "documentation",
            "client_copilot",
        ]

        delivery_checklist = [
            "Verify all required engineering artifacts are complete.",
            "Verify QA checks and acceptance criteria have been reviewed.",
            "Confirm outstanding client requirements and decisions.",
            "Confirm external providers and integrations.",
            "Confirm credentials are supplied securely.",
            "Confirm production configuration before deployment.",
            "Record final client approval where required.",
            "Prepare handover documentation.",
        ]

        deployment_requirements = [
            "Production credentials must be supplied securely.",
            "External integrations must be configured and authenticated.",
            "Provider-specific API limits and permissions must be verified.",
            "Production environment configuration must be reviewed.",
            "Monitoring and logging must be enabled.",
        ]

        client_handover_items = [
            "Project overview and business objective.",
            "Workflow and automation behavior.",
            "Configured integrations and dependencies.",
            "Required credentials and configuration responsibilities.",
            "Testing and acceptance results.",
            "Operational and support instructions.",
            "Known limitations and escalation procedures.",
        ]

        readiness = (
            project.deployment_readiness
            if project is not None
            else {}
        )

        outstanding_items = []

        if not readiness.get("qa_validation", False):
            outstanding_items.append("QA validation.")

        if not readiness.get("client_acceptance", False):
            outstanding_items.append("Final client acceptance.")

        if not readiness.get("provider_configuration", False):
            outstanding_items.append("Production provider configuration.")

        if not readiness.get("secure_credentials", False):
            outstanding_items.append("Secure production credentials.")

        if not readiness.get("monitoring_logging", False):
            outstanding_items.append("Production monitoring and logging.")

        risks = [
            "Production deployment must not proceed until required approvals are confirmed.",
            "External provider behavior may differ from development or test environments.",
            "Incomplete credentials or configuration may delay deployment.",
        ]

        package = DeliveryPackage(
            project_id=project_id,
            client_name=client_name,
            status="ready_for_final_review",
            completed_artifacts=completed_artifacts,
            delivery_checklist=delivery_checklist,
            deployment_requirements=deployment_requirements,
            client_handover_items=client_handover_items,
            outstanding_items=outstanding_items,
            risks=risks,
            production_ready=False,
            deployment_readiness=(
                dict(project.deployment_readiness)
                if project is not None
                else {}
            ),
        )

        self.state.set_agent(self.name)
        self.state.set_action("delivery_package_preparation")

        return package


delivery_agent = DeliveryAgent()
