"""Delivery preparation based on work that actually exists.

Preparing a handover checklist is not the same as exporting or deploying a
client product. This agent records only artifacts supplied by the pipeline.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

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
    exported_files: List[str] = field(default_factory=list)
    export_manifest: Optional[str] = None


class DeliveryAgent:
    """Prepare completed project work for final delivery or deployment."""

    name = "delivery"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def prepare(
        self,
        request: ClientRequest,
        project_id: str,
        *,
        artifact_evidence: Optional[Dict[str, Any]] = None,
    ) -> DeliveryPackage:
        """Prepare a checklist using only artifacts actually supplied.

        Values in artifact_evidence are pipeline outputs. A key is included
        only when its value exists; checklist entries are never counted as
        completed deliverables.
        """
        project = self.state.get_project()
        client_name = (
            project.client_name
            if project is not None
            else request.client_name or "Unknown Client"
        )

        evidence = artifact_evidence or {}
        completed_artifacts = sorted(
            name for name, value in evidence.items()
            if value is not None and value is not False
        )

        delivery_checklist = [
            "Verify the recorded project outputs against the client's agreed scope.",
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

        readiness = project.deployment_readiness if project is not None else {}
        outstanding_items = []

        if not completed_artifacts:
            outstanding_items.append("No completed project outputs have been recorded.")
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

        # The current pipeline records structured outputs but does not yet
        # export a complete client-owned handover bundle.
        outstanding_items.append(
            "Export the actual client deliverables and handover bundle."
        )

        risks = [
            "Production deployment must not proceed until required approvals are confirmed.",
            "External provider behavior may differ from development or test environments.",
            "Incomplete credentials or configuration may delay deployment.",
            "A recorded pipeline output is not proof that a downloadable client artifact has been exported.",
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
            deployment_readiness=dict(readiness),
        )

        self.state.set_agent(self.name)
        self.state.set_action("delivery_package_preparation")
        return package


delivery_agent = DeliveryAgent()
