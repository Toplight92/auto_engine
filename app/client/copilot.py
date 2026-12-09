"""Custodian guidance for every stage of an Auto Engine project.

The custodian is the human owner/operator who receives client work, oversees
engineering, and communicates decisions. This copilot explains progress,
teaches the relevant concepts, and prepares client communication; it never
contacts clients or approves actions on the custodian's behalf.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

from app.core.models import Project
from app.core.state import EngineState, engine_state


STAGE_GUIDANCE = {
    "intake": (
        "We are recording the client's goal, intended users, constraints, and expected result.",
        "Intake turns a broad request into a clear job brief. Missing details now can cause rework later.",
        "A project brief is the agreed description of what the client wants, who will use it, and what success means.",
        "Review the client's request and identify unclear outcomes, users, deadlines, budget, or delivery expectations.",
        "Confirm the goal, intended users, deadline, budget or hosting limits, and what the client will consider a successful result.",
    ),
    "requirements": (
        "We are separating confirmed requirements from assumptions and identifying information still needed.",
        "Requirements are the specific things the finished product must do or contain.",
        "A requirement should be clear enough to test. For example, 'send an alert when an order is overdue' is testable; 'make it smart' is not.",
        "Check each requirement and mark whether it is confirmed, assumed, or still unanswered.",
        "Please confirm the outstanding business rules and acceptance criteria before we lock the design.",
    ),
    "classification": (
        "We are identifying the project type and breaking the request into the capabilities it needs.",
        "Classification helps Auto Engine select the right specialist skills and tools instead of treating every job as the same kind of automation.",
        "A capability is a specific ability such as data analysis, website development, design, database access, or messaging.",
        "Review the capability list and note any service that needs client access, paid provider access, or a human decision.",
        "Please confirm which existing platforms or services the solution must connect to and who can authorize access.",
    ),
    "capability_upgrade": (
        "We are checking or acquiring a capability that is not yet verified as executable.",
        "Auto Engine must prove that a skill or integration works before relying on it in the client's project.",
        "A listed tool or generated plan is not proof of a working capability; it must be implemented, tested, and audited.",
        "Do not promise a delivery date for the blocked part until the capability is verified. Review the reported gap and any approval request.",
        "We have identified a capability or access dependency. Please confirm the required provider, account permissions, or approved alternative.",
    ),
    "architecture": (
        "We are designing the components, data flow, integrations, and operating model before implementation.",
        "Architecture is the blueprint: it explains how the parts fit together and how information moves.",
        "A data flow describes where information starts, how it is processed, and where the result goes.",
        "Review the proposed workflow and confirm that it matches the client's real business process.",
        "Please review the proposed process and confirm that the steps, roles, and exception rules reflect how your team works.",
    ),
    "implementation": (
        "We are building the project-specific logic, assets, workflows, and integrations described in the approved design.",
        "Implementation is where the blueprint becomes a working product or concrete deliverable.",
        "An integration connects separate systems through an API, connector, or controlled data exchange. Credentials and permissions must be handled securely.",
        "Track completed components, unresolved dependencies, and any change that would affect scope. Never describe a scaffold as a finished product.",
        "We are building the agreed components. We will contact you if a business rule, sample data, or authorized system access is needed.",
    ),
    "qa": (
        "We are testing the work against requirements and checking expected, invalid, and failure scenarios.",
        "Quality assurance checks whether the product behaves correctly and safely, not just whether it looks complete.",
        "A test case defines an input or situation and the result that should happen. Failed tests must be fixed or explicitly accepted as limitations.",
        "Review failed checks and blockers. Do not approve handover while critical acceptance or security checks remain unresolved.",
        "We are validating the agreed functions and edge cases. We will share any issue that needs your decision or acceptance.",
    ),
    "documentation": (
        "We are preparing the technical and user documentation needed to review, operate, and maintain the deliverable.",
        "Documentation makes the work understandable and usable by people who did not build it.",
        "An operating guide should explain setup, normal use, permissions, troubleshooting, and recovery where relevant.",
        "Check that the package includes the instructions, known limitations, ownership details, and support boundaries.",
        "We are preparing the operating instructions and documenting any remaining limitations before handover.",
    ),
    "client_update": (
        "We are preparing a clear progress update and identifying any client decisions still needed.",
        "This checkpoint turns engineering progress into a concise business update the client can understand.",
        "Keep internal technical detail separate from the client message; share only verified progress and clearly stated dependencies.",
        "Review the suggested message and edit it to match the actual evidence before sending.",
        "We have reached a project review checkpoint. We will summarize verified progress and identify any input needed from you.",
    ),
    "delivery": (
        "We are preparing the agreed files, source, deployment, operating instructions, and handover checks.",
        "Delivery is not just sending a file. The client must receive the agreed product and know how to use and own it.",
        "A handover package should identify what was delivered, where it runs, who controls access, known limitations, and how independence was verified.",
        "Confirm the actual deliverables and acceptance evidence. Do not claim deployment, handover, or independence unless each has been completed and verified.",
        "We are preparing the deliverables and handover information. We will confirm the final contents and any client acceptance steps.",
    ),
}


@dataclass
class CopilotReport:
    """Structured, stage-specific guidance for the human custodian."""

    project_id: Optional[str]
    stage: str
    completed: List[str] = field(default_factory=list)
    current_work: str = ""
    pending_information: List[str] = field(default_factory=list)
    pending_decisions: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    custodian_guidance: List[str] = field(default_factory=list)
    client_message: str = ""
    next_steps: List[str] = field(default_factory=list)
    plain_language_explanation: str = ""
    technical_explanation: str = ""
    learning_note: str = ""
    custodian_action: str = ""
    suggested_client_question: str = ""
    evidence_to_check: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class ClientCopilot:
    """Generate internal teaching, progress, and client-facing guidance."""

    name = "client_copilot"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def generate_report(self, project: Project) -> CopilotReport:
        stage = project.current_stage
        guidance = STAGE_GUIDANCE.get(stage, (
            f"We are working at the {stage} stage.",
            "This is a project lifecycle checkpoint.",
            "The current stage should have a defined output and a way to verify it.",
            "Review the current project record and confirm the next authorized action.",
            "We are progressing with the agreed work and will contact you if your input is required.",
        ))
        current_work, plain, technical, action, client_question = guidance

        pending_information: List[str] = []
        pending_decisions: List[str] = []
        risks: List[str] = []

        if not project.requirements:
            pending_information.append("Project requirements have not yet been recorded or confirmed.")
        if stage in {"architecture", "implementation", "qa", "documentation", "delivery"} and not project.architecture:
            risks.append("Architecture evidence is not present in the project record.")
        if project.approvals:
            pending_decisions.append("Review outstanding approval items recorded for this project.")
        if project.integrations:
            risks.append("Verify provider authentication, permissions, and API behavior before production use.")
        if stage == "capability_upgrade":
            pending_decisions.append("A capability gap must be resolved and re-audited before dependent work proceeds.")

        completed = self._completed_stages(stage)
        next_steps = [
            action,
            "Review the evidence and unresolved items for this stage.",
            "Move to the next stage only when its entry conditions are satisfied.",
        ]
        evidence = self._evidence_for(project, stage)
        client_message = self._build_client_message(project, current_work, pending_information, client_question)

        self.state.set_agent(self.name)
        self.state.set_action("custodian_guidance_report")
        return CopilotReport(
            project_id=project.project_id,
            stage=stage,
            completed=completed,
            current_work=current_work,
            pending_information=pending_information,
            pending_decisions=pending_decisions,
            risks=risks,
            custodian_guidance=[action],
            client_message=client_message,
            next_steps=next_steps,
            plain_language_explanation=plain,
            technical_explanation=technical,
            learning_note=technical,
            custodian_action=action,
            suggested_client_question=client_question if pending_information or pending_decisions or stage in {"intake", "requirements", "capability_upgrade", "architecture"} else "",
            evidence_to_check=evidence,
        )

    def record_stage_update(self, project: Project) -> CopilotReport:
        """Persist a stage snapshot so the custodian can review the full journey."""
        report = self.generate_report(project)
        timeline = project.agent_outputs.setdefault("custodian_timeline", [])
        if not isinstance(timeline, list):
            timeline = []
            project.agent_outputs["custodian_timeline"] = timeline
        snapshot = report.to_dict()
        if not timeline or timeline[-1].get("stage") != project.current_stage:
            timeline.append(snapshot)
        else:
            timeline[-1] = snapshot
        project.agent_outputs["client_copilot"] = snapshot
        return report

    def _evidence_for(self, project: Project, stage: str) -> List[str]:
        evidence = [f"Project record: {project.project_id}", f"Current stage: {stage}"]
        if project.requirements:
            evidence.append(f"Recorded requirements: {len(project.requirements)}")
        if project.architecture:
            evidence.append("Architecture is present in the project record.")
        if project.workflow:
            evidence.append("Workflow definition is present in the project record.")
        if project.integrations:
            evidence.append(f"Recorded integrations: {len(project.integrations)}")
        if stage == "qa":
            evidence.append("Check the QA plan and execution-validation results.")
        if stage == "delivery":
            evidence.append("Check the delivery package, deployment result, acceptance, and independence evidence.")
        return evidence

    def _completed_stages(self, current_stage: str) -> List[str]:
        stages = (
            "intake", "requirements", "classification", "capability_upgrade",
            "architecture", "implementation", "qa", "documentation",
            "client_update", "delivery",
        )
        if current_stage not in stages:
            return []
        return list(stages[:stages.index(current_stage)])

    def _build_client_message(
        self,
        project: Project,
        current_work: str,
        pending_information: List[str],
        suggested_question: str,
    ) -> str:
        name = project.client_name or "there"
        message = f"Hello {name},\n\n{current_work} "
        if pending_information:
            message += "Before proceeding, we need to confirm a few project details. "
            message += suggested_question
        else:
            message += "We will keep you informed if your input or approval is required."
        return message


client_copilot = ClientCopilot()
