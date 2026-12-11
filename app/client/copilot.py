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
    why_this_work_matters: str = ""
    expected_client_outcome: str = ""
    delivery_method: str = ""
    handover_explanation: str = ""
    independence_status: str = ""
    maintenance_boundary: str = ""
    deliverables_summary: str = ""
    client_usage_guidance: str = ""
    work_details: List[str] = field(default_factory=list)
    business_value_explanation: str = ""
    capability_upgrade_status: List[str] = field(default_factory=list)
    qa_findings: List[str] = field(default_factory=list)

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

        completed = self._completed_stages(project)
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
            why_this_work_matters=self._why_this_work_matters(stage),
            expected_client_outcome=self._expected_client_outcome(project),
            delivery_method=self._delivery_method(project),
            handover_explanation=self._handover_explanation(project),
            independence_status=self._independence_status(project),
            maintenance_boundary=(
                "Any work requested after handover is a separate, authorized maintenance engagement. "
                "It needs its own scope, approval, access review, regression testing, and updated handover. "
                "Auto Engine does not remain a required background service after delivery."
            ),
            deliverables_summary=self._deliverables_summary(project),
            client_usage_guidance=self._client_usage_guidance(project),
            work_details=self._work_details(project),
            business_value_explanation=self._business_value_explanation(project, stage),
            capability_upgrade_status=self._capability_upgrade_status(project),
            qa_findings=self._qa_findings(project),
        )

    def record_stage_update(self, project: Project) -> CopilotReport:
        """Persist a stage snapshot so the custodian can review the full journey."""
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
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        for key, label in (
            ("qa_plan", "QA plan"),
            ("execution_validation", "execution validation result"),
            ("documentation", "operating documentation"),
            ("delivery", "delivery package"),
            ("client_runtime_manifest", "client runtime contract"),
            ("client_runtime_package", "generated client runtime package"),
            ("deployment_result", "deployment result"),
            ("handover", "handover record"),
            ("independence_verification", "independence verification"),
        ):
            if outputs.get(key) is not None:
                evidence.append(f"{label} is recorded in the project outputs.")
        validation = outputs.get("execution_validation")
        validation_passed = self._read_value(validation, "passed")
        if validation_passed is True:
            evidence.append("Recorded workflow execution validation passed.")
        elif validation_passed is False:
            evidence.append("Recorded workflow execution validation failed; review its failures.")
        if stage == "delivery":
            evidence.append("Check the actual deliverables, deployment result, client acceptance, handover record, and independence evidence.")
        return evidence

    @staticmethod
    def _read_value(source: Any, key: str) -> Any:
        if isinstance(source, dict):
            return source.get(key)
        return getattr(source, key, None)

    def _why_this_work_matters(self, stage: str) -> str:
        explanations = {
            "intake": "A clear brief prevents Auto Engine from solving the wrong problem or making assumptions about the client's needs.",
            "requirements": "Confirmed, testable requirements give the build and final QA a shared definition of success.",
            "classification": "Correctly identifying the work and required capabilities helps select suitable specialists, tools, and integrations.",
            "capability_upgrade": "The project must not depend on a capability that has only been proposed; it needs implementation, verification, and any required approval.",
            "architecture": "A reviewed blueprint reduces integration mistakes and explains how the client's information and processes will flow.",
            "implementation": "Building the agreed components turns the approved design into the client's actual product or usable deliverables.",
            "qa": "Testing catches defects and unsafe behavior before the client relies on the result.",
            "documentation": "Clear instructions let the client and their team understand, operate, troubleshoot, and maintain what is delivered.",
            "client_update": "A verified progress update keeps the client informed without overstating unfinished work.",
            "delivery": "Packaging and handover make the result usable and transferable instead of leaving it dependent on the engineering workspace.",
            "handover": "A documented handover transfers the agreed files, access, ownership responsibilities, operating instructions, and limitations.",
            "independence_verification": "The shutdown test checks that the client's product keeps working without Auto Engine running or connected.",
            "maintenance": "Treating later changes as a separate engagement protects scope, access, accountability, and the client's ownership of the live product.",
        }
        return explanations.get(stage, "This checkpoint helps ensure the work is understandable, verifiable, and aligned with the client's agreed outcome.")

    def _expected_client_outcome(self, project: Project) -> str:
        description = (project.description or project.title or "").strip()
        if description:
            return f"The intended result is the client solution described in the project brief: {description}"
        return "The client should receive the specific product or deliverables agreed in the confirmed requirements. The exact outcome must be taken from the project brief, not assumed."

    def _delivery_method(self, project: Project) -> str:
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        explicit = outputs.get("delivery_method") or outputs.get("selected_delivery_method")
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip()
        delivery = outputs.get("delivery")
        recorded = self._read_value(delivery, "delivery_method")
        if isinstance(recorded, str) and recorded.strip():
            return recorded.strip()
        return "Not yet selected or recorded. The method must follow the approved project requirements: downloadable artifacts, a hosted application, an independently running automation, or a combination."

    def _handover_explanation(self, project: Project) -> str:
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        handover = outputs.get("handover")
        if handover:
            return "A handover record exists in the project outputs. Review its actual contents to confirm which artifacts, access, ownership steps, operating instructions, and limitations were transferred."
        return "Handover is not yet evidenced. Before calling it complete, record exactly what the client receives, how they access and use it, who owns the hosting and credentials, the operating and recovery instructions, known limitations, and the client's acceptance."

    def _independence_status(self, project: Project) -> str:
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        result = outputs.get("independence_verification") or outputs.get("independence_test")
        if not result:
            return "NOT VERIFIED. A runtime manifest or generated scaffold is not proof of deployment or independent operation. The product must be tested while Auto Engine is stopped or disconnected."
        passed = self._read_value(result, "passed")
        stopped = self._read_value(result, "auto_engine_stopped") is True
        disconnected = self._read_value(result, "engine_disconnected") is True
        if passed is True and (stopped or disconnected):
            return "VERIFIED by a recorded passing test performed while Auto Engine was stopped or disconnected. Review the test evidence and tested product version."
        return "A test record exists, but independence is NOT VERIFIED: it must pass and explicitly prove Auto Engine was stopped or disconnected during the test."

    def _deliverables_summary(self, project: Project) -> str:
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        delivery = outputs.get("delivery")
        artifacts = self._read_value(delivery, "completed_artifacts") or []
        package = outputs.get("client_runtime_package")
        package_status = self._read_value(package, "package_status")
        parts = []
        if artifacts:
            parts.append("Delivery preparation currently lists these artifact categories: " + ", ".join(str(item) for item in artifacts) + ".")
            parts.append("This preparation list is not proof that every concrete file or product has been generated and verified.")
        if package_status == "generated_scaffold":
            parts.append("The client runtime package is currently a generated scaffold; its business task handlers are not implemented, so it is not a finished client product.")
        if not parts:
            return "No concrete deliverables or handover manifest are recorded yet. Confirm the actual files, source, hosted service, or automation that the client will receive."
        return " ".join(parts)

    def _client_usage_guidance(self, project: Project) -> str:
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        documentation = outputs.get("documentation")
        workflow_steps = self._read_value(documentation, "workflow_summary") or []
        handover_steps = self._read_value(documentation, "handover_steps") or []
        if workflow_steps:
            summary = "The current project documentation describes this workflow: " + " ".join(str(step) for step in workflow_steps) + "."
            if handover_steps:
                summary += " Handover preparation also lists: " + " ".join(str(step) for step in handover_steps) + "."
            summary += " A client-facing operating guide must still explain the actual access method, normal user actions, exception handling, and support route for the delivered product."
            return summary
        return "Client-specific usage instructions are not yet recorded. Before handover, document how the client accesses the product, the steps they perform, what outputs to expect, how errors are handled, and where to get support."

    def _work_details(self, project: Project) -> List[str]:
        """Describe only concrete components recorded in the current project."""
        details: List[str] = []
        architecture = project.architecture
        components = self._read_value(architecture, "components") or []
        for component in components:
            name = self._read_value(component, "name") or self._read_value(component, "component")
            purpose = self._read_value(component, "description") or self._read_value(component, "purpose")
            if name:
                details.append(f"Architecture component: {name}" + (f" — {purpose}" if purpose else ""))

        workflow = project.workflow
        trigger = self._read_value(workflow, "trigger")
        if trigger:
            details.append(f"Workflow trigger: {trigger}")
        steps = self._read_value(workflow, "steps") or []
        for index, step in enumerate(steps, start=1):
            name = self._read_value(step, "name") or f"Step {index}"
            action = self._read_value(step, "action") or self._read_value(step, "description")
            details.append(f"Workflow step {index}: {name}" + (f" — {action}" if action else ""))

        for integration in project.integrations or []:
            system = self._read_value(integration, "system") or self._read_value(integration, "name")
            kind = self._read_value(integration, "integration_type")
            if system:
                details.append(f"Planned integration: {system}" + (f" ({kind})" if kind else ""))

        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        implementation = outputs.get("implementation")
        results = self._read_value(implementation, "results") or []
        for result in results:
            tool = self._read_value(result, "tool_name")
            status = self._read_value(result, "status")
            if tool:
                details.append(f"Implementation record: {tool}" + (f" — {status}" if status else ""))
        if not details:
            details.append("No component-level architecture, workflow, integration, or implementation details are recorded yet. The Custodian should not infer what has been built.")
        return details

    def _business_value_explanation(self, project: Project, stage: str) -> str:
        workflow = project.workflow
        steps = self._read_value(workflow, "steps") or []
        integrations = project.integrations or []
        if steps and integrations:
            return (
                f"The recorded design contains {len(steps)} workflow step(s) and "
                f"{len(integrations)} planned integration(s). The intended business benefit is "
                "to move information between the client's systems and carry out the agreed steps "
                "with less manual handling. This is the design intent; actual automation must "
                "still be confirmed by successful execution and QA evidence."
            )
        if steps:
            return (
                f"The recorded workflow contains {len(steps)} step(s). It is intended to make "
                "the client's agreed process more consistent and reduce repetitive manual work. "
                "Do not claim time savings or successful automation until execution is verified."
            )
        return (
            "The business benefit must be tied to the client's confirmed requirements. "
            "The current project record does not yet contain enough workflow detail to explain "
            "a specific operational benefit without making assumptions."
        )

    def _qa_findings(self, project: Project) -> List[str]:
        """Translate recorded QA failures into consequences and corrective actions."""
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        findings: List[str] = []
        validation = outputs.get("execution_validation")
        qa_result = outputs.get("qa_result")

        for label, result in (("Workflow execution validation", validation), ("QA execution", qa_result)):
            if result is None:
                continue
            passed = self._read_value(result, "passed")
            status = self._read_value(result, "status")
            failures = self._read_value(result, "failures") or []
            if passed is True:
                findings.append(f"{label}: recorded as passed. Review the test evidence and tested version.")
                continue
            if passed is False or str(status or "").upper() in {"FAILED", "FAIL", "ERROR"}:
                if failures:
                    for failure in failures:
                        findings.append(
                            f"{label} failed: {failure}. This can prevent the affected workflow or requirement from being relied on. "
                            "Correct the cause, rerun the relevant test, and record passing evidence before handover."
                        )
                else:
                    findings.append(
                        f"{label} is recorded as failed, but no failure details are stored. "
                        "Inspect the test output, identify the failing requirement, correct it, and rerun the test before handover."
                    )
            elif status:
                findings.append(f"{label} status is '{status}'; it is not evidence of a passing test.")

        if not findings:
            qa_plan = outputs.get("qa_plan")
            if qa_plan is not None:
                findings.append(
                    "A QA test plan is recorded, but no QA execution result is recorded. "
                    "The existence of planned tests does not mean they passed; execute them and save the results."
                )
            else:
                findings.append(
                    "No QA execution result is recorded yet. Do not describe the product as tested or approved for handover."
                )
        return findings

    def _capability_upgrade_status(self, project: Project) -> List[str]:
        """Explain upgrade progress without confusing registration with activation."""
        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        plans = outputs.get("upgrade_plans") or []
        if not isinstance(plans, (list, tuple)):
            plans = [plans]

        summaries: List[str] = []
        for plan in plans:
            capability = self._read_value(plan, "capability") or "unnamed capability"
            status = str(self._read_value(plan, "status") or "unknown").lower()
            decision = str(self._read_value(plan, "decision") or "not recorded").lower()
            selected = self._read_value(plan, "selected_solution")
            tests_passed = self._read_value(plan, "automated_tests_passed") is True
            approval = self._read_value(plan, "approval_request")
            quarantined = self._read_value(plan, "quarantined") is True
            reasons = self._read_value(plan, "reasons") or []

            if status == "active" or decision == "already_available":
                state = "Already available: the capability audit reported it production-ready."
            elif quarantined or status == "quarantined":
                state = "Quarantined: security or validation checks blocked progression; it must not be used."
            elif status == "rejected" or decision == "reject":
                state = "Rejected by the security policy; it must not be activated."
            elif status == "implementation_pending":
                state = (
                    "Security checks passed and a version was registered, but the executable "
                    "implementation is still pending. The capability remains disabled."
                )
            elif status == "proposed":
                state = "Proposed only: research or planning is not proof of a working capability."
            else:
                state = f"Current recorded state: {status}; do not treat it as active without explicit readiness evidence."

            details = [f"{capability}: {state}"]
            if selected:
                details.append(f"Selected solution: {selected}.")
            details.append(
                "Isolated executable tests passed."
                if tests_passed
                else "Isolated executable tests are not recorded as passed."
            )
            if approval:
                approval_status = self._read_value(approval, "status") or "request recorded"
                details.append(f"Human implementation approval: {approval_status}.")
            elif status == "implementation_pending":
                details.append("No completed implementation approval is recorded.")
            if reasons:
                details.append("Recorded blockers or notes: " + "; ".join(str(item) for item in reasons[:4]))
            summaries.append(" ".join(details))

        if not summaries:
            legacy = outputs.get("capability_upgrade_result") or outputs.get("capability_upgrade")
            if legacy is not None:
                status = str(self._read_value(legacy, "status") or "unknown").lower()
                summaries.append(
                    f"Legacy capability-upgrade record found with status '{status}'. "
                    "Its evidence must be checked before treating the capability as active."
                )
            else:
                summaries.append(
                    "No capability-upgrade plan is recorded for this project. "
                    "Do not assume a capability has been acquired or activated."
                )
        return summaries

    def _completed_stages(self, project: Project) -> List[str]:
        """List prior stages only when the project record contains supporting evidence."""
        stages = (
            "intake", "requirements", "classification", "capability_upgrade",
            "architecture", "implementation", "qa", "documentation",
            "client_update", "delivery",
        )
        current_stage = project.current_stage
        if current_stage not in stages:
            return []

        outputs = project.agent_outputs if isinstance(project.agent_outputs, dict) else {}
        execution_validation = outputs.get("execution_validation")
        qa_passed = self._read_value(execution_validation, "passed") is True
        evidence = {
            "intake": bool(project.description or project.title or outputs.get("request") or outputs.get("intake")),
            "requirements": bool(project.requirements),
            "classification": outputs.get("classification") is not None,
            "capability_upgrade": any(
                outputs.get(key) is not None
                for key in ("capability_upgrade", "capability_upgrade_result", "capability_activation")
            ),
            "architecture": bool(project.architecture or outputs.get("architecture")),
            "implementation": outputs.get("implementation") is not None,
            "qa": qa_passed or outputs.get("qa_result") is not None,
            "documentation": outputs.get("documentation") is not None,
            "client_update": bool(project.client_updates or outputs.get("client_copilot")),
            "delivery": outputs.get("delivery") is not None,
        }
        return [
            stage for stage in stages[:stages.index(current_stage)]
            if evidence.get(stage, False)
        ]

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
