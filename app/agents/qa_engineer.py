"""QA engineering agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.agents.architect import ArchitecturePlan
from app.agents.workflow_engineer import WorkflowDefinition
from app.agents.integration_engineer import IntegrationPlan
from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class TestCase:
    """One automation test case."""

    test_id: str
    name: str
    category: str
    objective: str
    expected_result: str
    priority: str = "medium"


@dataclass
class QAPlan:
    """Structured quality-assurance plan."""

    test_cases: List[TestCase] = field(default_factory=list)
    security_checks: List[str] = field(default_factory=list)
    regression_checks: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)


@dataclass
class ExecutionValidationResult:
    """Independent validation of a workflow controller's execution evidence."""

    passed: bool
    status: str
    expected_steps: List[str] = field(default_factory=list)
    verified_steps: List[str] = field(default_factory=list)
    failures: List[str] = field(default_factory=list)


class QAEngineerAgent:
    """Design tests and quality checks for automation projects."""

    name = "qa_engineer"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def validate_execution(
        self,
        workflow: WorkflowDefinition,
        implementation: object,
    ) -> ExecutionValidationResult:
        """Validate execution evidence without invoking tools or repeating side effects."""

        expected_steps = [
            step.name
            for step in list(getattr(workflow, "steps", []) or [])
            if getattr(step, "tool_name", None)
            and getattr(step, "tool_name", None) != "workflow_engine"
        ]
        failures: List[str] = []
        verified_steps: List[str] = []

        if not expected_steps:
            failures.append("Workflow has no explicitly mapped child actions.")
        if not bool(getattr(implementation, "success", False)):
            failures.append("Implementation did not report successful completion.")

        results = list(getattr(implementation, "results", []) or [])
        controller_results = [
            item for item in results
            if isinstance(item, dict) and item.get("tool_name") == "workflow_engine"
        ]
        if len(controller_results) != 1:
            failures.append("Expected exactly one workflow-controller execution.")
            output = {}
        else:
            output = controller_results[0].get("output")
            if not isinstance(output, dict):
                output = {}
                failures.append("Workflow controller did not return structured execution evidence.")

        if output:
            if output.get("success") is not True or output.get("status") != "COMPLETED":
                failures.append("Workflow controller did not report completed execution.")
            if output.get("dry_run") is not False:
                failures.append("Workflow execution was a dry run, not an actual execution.")
            if output.get("pending_steps"):
                failures.append("Workflow contains pending steps.")
            if output.get("failed_step"):
                failures.append("Workflow contains a failed step.")

            step_results = output.get("step_results")
            if not isinstance(step_results, list):
                step_results = []
                failures.append("Workflow step evidence is missing or malformed.")

            for step_name in expected_steps:
                matches = [
                    item for item in step_results
                    if isinstance(item, dict) and item.get("step") == step_name
                ]
                if (
                    len(matches) == 1
                    and matches[0].get("status") == "completed"
                    and matches[0].get("verified") is True
                ):
                    verified_steps.append(step_name)
                else:
                    failures.append(
                        f"Workflow action was not evidenced as completed: {step_name}"
                    )

            if output.get("completed_steps") != expected_steps:
                failures.append("Completed workflow steps do not exactly match planned actions.")

        if getattr(workflow, "unmapped_tools", []):
            failures.append("Workflow still contains unmapped tools or capabilities.")

        passed = not failures
        self.state.set_agent(self.name)
        self.state.set_action("workflow_execution_evidence_validation")
        return ExecutionValidationResult(
            passed=passed,
            status="PASSED" if passed else "FAILED",
            expected_steps=expected_steps,
            verified_steps=verified_steps,
            failures=failures,
        )

    def create_test_plan(
        self,
        request: ClientRequest,
        architecture: ArchitecturePlan,
        workflow: WorkflowDefinition,
        integration_plan: IntegrationPlan,
    ) -> QAPlan:
        """Create a structured QA plan."""

        test_cases: List[TestCase] = []

        test_cases.append(
            TestCase(
                test_id="TC-001",
                name="Valid trigger",
                category="functional",
                objective="Verify that a valid triggering event starts the workflow.",
                expected_result="The workflow starts and processes the event.",
                priority="high",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-002",
                name="Invalid input",
                category="validation",
                objective="Verify that invalid or incomplete input is rejected safely.",
                expected_result="Invalid input is detected, logged, and routed to error handling.",
                priority="high",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-003",
                name="Workflow action execution",
                category="functional",
                objective="Verify that required workflow actions execute in the correct order.",
                expected_result="All required actions execute according to the workflow definition.",
                priority="high",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-004",
                name="Integration response validation",
                category="integration",
                objective="Verify that external system responses are validated.",
                expected_result="Valid responses continue processing and invalid responses are handled safely.",
                priority="high",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-005",
                name="Recoverable integration failure",
                category="error_handling",
                objective="Verify safe handling of a temporary external service failure.",
                expected_result="The system retries when appropriate or escalates after retry limits.",
                priority="medium",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-006",
                name="Human escalation",
                category="human_in_loop",
                objective="Verify that uncertain or high-risk cases are routed to a human.",
                expected_result="Automation pauses and the appropriate human receives the escalation.",
                priority="high",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-007",
                name="Duplicate event",
                category="edge_case",
                objective="Verify that duplicate triggering events do not create unintended duplicate actions.",
                expected_result="Duplicate events are detected or handled according to project rules.",
                priority="medium",
            )
        )

        test_cases.append(
            TestCase(
                test_id="TC-008",
                name="Workflow completion",
                category="functional",
                objective="Verify that successful workflows complete and are recorded.",
                expected_result="The workflow completes and its result is logged.",
                priority="medium",
            )
        )

        security_checks = [
            "Verify that credentials are never hard-coded.",
            "Verify that secrets are not exposed in logs.",
            "Verify HTTPS is used for external network communication.",
            "Verify integration permissions follow least privilege.",
            "Verify sensitive data is protected during processing.",
            "Verify important security-relevant actions are auditable.",
        ]

        regression_checks = [
            "Re-run previously successful tests after changes.",
            "Verify existing workflow behavior remains unchanged after modifications.",
            "Verify integrations still authenticate correctly.",
            "Verify error handling still behaves as expected.",
            "Verify logging remains functional after changes.",
        ]

        acceptance_criteria = [
            "Required workflow paths execute correctly.",
            "Invalid inputs are handled safely.",
            "External integration responses are validated.",
            "Exceptions are logged and escalated appropriately.",
            "Sensitive credentials remain protected.",
            "Human approval checkpoints work when required.",
            "The system produces the expected business outcome.",
        ]

        risks = [
            "External API availability may affect integration testing.",
            "Incomplete client requirements may cause test gaps.",
            "Provider-specific behavior must be verified during integration testing.",
            "AI-generated outputs may require additional validation.",
        ]

        plan = QAPlan(
            test_cases=test_cases,
            security_checks=security_checks,
            regression_checks=regression_checks,
            acceptance_criteria=acceptance_criteria,
            risks=risks,
        )

        self.state.set_agent(self.name)
        self.state.set_action("qa_plan_creation")

        return plan


qa_engineer_agent = QAEngineerAgent()
