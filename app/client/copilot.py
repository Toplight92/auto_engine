"""Simple guidance for the Auto Engine Custodian.

The Copilot explains project progress, identifies what the Custodian needs to do,
and makes approval requests clear. It never grants authorization itself.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from app.core.models import Project
from app.core.state import EngineState, engine_state


STAGE_GUIDANCE = {
    "intake": (
        "We are reviewing the client's request and recording what they need.",
        "This makes sure Auto Engine understands the job before work begins.",
        "Review the request and clarify anything important that is missing.",
        "Confirm the client's goal and any missing project details.",
    ),
    "requirements": (
        "We are confirming exactly what the finished work must do.",
        "These requirements will guide the build and the final checks.",
        "Review any unanswered questions and confirm the client's expectations.",
        "Once the requirements are clear, Auto Engine can plan the solution.",
    ),
    "classification": (
        "We are identifying the skills and tools this project needs.",
        "This helps Auto Engine choose the right way to complete the job.",
        "Tell us if the client requires a particular platform, service, or account.",
        "Auto Engine will check that the required capabilities are available.",
    ),
    "capability_upgrade": (
        "We are checking or developing a capability needed for this project.",
        "Auto Engine must verify that the capability works before relying on it.",
        "Review any access or approval request shown below.",
        "Work that depends on this capability can continue when it is ready.",
    ),
    "architecture": (
        "We are planning how the parts of the solution will work together.",
        "This is the plan Auto Engine will follow when building the project.",
        "Check that the proposed process matches what the client actually needs.",
        "After the plan is settled, implementation can begin.",
    ),
    "implementation": (
        "We are building the solution and connecting the required parts.",
        "This is where the approved plan becomes the client's product or deliverable.",
        "Provide any missing information or authorization requested below.",
        "When the build is ready, Auto Engine will test it.",
    ),
    "qa": (
        "We are testing the work to make sure it behaves as expected.",
        "Testing helps find problems before the client relies on the result.",
        "Review any issue that needs a business decision or your approval.",
        "Failed checks must be addressed before the work is handed over.",
    ),
    "documentation": (
        "We are preparing the instructions and information needed to use the work.",
        "The client should be able to understand and operate what is delivered.",
        "Review any important instructions or decisions that need your attention.",
        "The next step is to prepare the final handover.",
    ),
    "client_update": (
        "We are reviewing progress and preparing for the next project step.",
        "This keeps the work aligned with the client's request.",
        "Respond to any question or decision raised by Auto Engine.",
        "The project will move forward when outstanding items are resolved.",
    ),
    "delivery": (
        "We are preparing the finished work for delivery and handover.",
        "The client needs to receive the agreed product and know how to use it.",
        "Review the deliverables and complete any outstanding approval or handover action.",
        "Once the handover requirements are met, the project can be handed to the client.",
    ),
}


@dataclass
class CopilotReport:
    """A short, practical update for the Custodian."""

    project_id: Optional[str]
    stage: str
    current_work: str = ""
    what_it_means: str = ""
    custodian_action: str = ""
    authorization_needed: List[str] = field(default_factory=list)
    next_step: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ClientCopilot:
    """Guide the Custodian; do not act or approve on their behalf."""

    name = "client_copilot"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def generate_report(self, project: Project) -> CopilotReport:
        current_work, meaning, action, next_step = STAGE_GUIDANCE.get(
            project.current_stage,
            (
                f"Auto Engine is working on the {project.current_stage} stage.",
                "This is part of completing the client's project.",
                "Review any request for information or authorization.",
                "Auto Engine will continue with the next project task.",
            ),
        )
        authorizations = self._authorization_requests(project)

        if authorizations:
            action = "Review the authorization request(s) below and approve or decline each one. Auto Engine will wait where approval is required."

        self.state.set_agent(self.name)
        self.state.set_action("custodian_guidance_report")
        return CopilotReport(
            project_id=project.project_id,
            stage=project.current_stage,
            current_work=current_work,
            what_it_means=meaning,
            custodian_action=action,
            authorization_needed=authorizations,
            next_step=next_step,
        )

    def _authorization_requests(self, project: Project) -> List[str]:
        """Explain recorded pending approvals without treating them as approved."""
        requests: List[str] = []

        def add_request(item: Any, fallback: str = "Project action") -> None:
            status = str(self._read(item, "status") or "pending").lower()
            if status in {"approved", "rejected", "declined", "cancelled", "canceled"}:
                return
            action = (
                self._read(item, "action")
                or self._read(item, "type")
                or self._read(item, "name")
                or fallback
            )
            target = self._read(item, "target") or self._read(item, "capability")
            reason = (
                self._read(item, "reason")
                or self._read(item, "details")
                or self._read(item, "description")
            )
            message = f"Authorization required for {action}"
            if target:
                message += f" ({target})"
            if reason:
                message += f": {reason}"
            else:
                message += ". Please review the requested action before approving."
            if message not in requests:
                requests.append(message)

        for approval in project.approvals or []:
            add_request(approval)

        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        for request in outputs.get("approval_requests", []) or []:
            add_request(request)

        plans = outputs.get("upgrade_plans", []) or []
        if not isinstance(plans, (list, tuple)):
            plans = [plans]
        for plan in plans:
            request = self._read(plan, "approval_request")
            if request:
                add_request(
                    request,
                    fallback=f"capability implementation for {self._read(plan, 'capability') or 'this project'}",
                )

        deployment = outputs.get("deployment_authorization")
        if deployment is not None and self._read(deployment, "authorized") is False:
            failed = self._read(deployment, "failed_checks") or []
            if any("approval" in str(check).lower() for check in failed):
                add_request(
                    {
                        "action": "production deployment",
                        "reason": "Deployment is waiting for the required project approval.",
                        "status": "pending",
                    }
                )

        return requests

    @staticmethod
    def _read(source: Any, key: str) -> Any:
        if isinstance(source, dict):
            return source.get(key)
        return getattr(source, key, None)

    def record_stage_update(self, project: Project) -> CopilotReport:
        """Save the latest simple Custodian update and retain its timeline."""
        report = self.generate_report(project)
        timeline = project.agent_outputs.setdefault("custodian_timeline", [])
        if not isinstance(timeline, list):
            timeline = []
            project.agent_outputs["custodian_timeline"] = timeline
        snapshot = report.to_dict()
        if not timeline or timeline[-1] != snapshot:
            timeline.append(snapshot)
        project.agent_outputs["client_copilot"] = snapshot
        return report


client_copilot = ClientCopilot()
