"""Regression tests for the Auto Engine orchestration pipeline."""

import unittest
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from app.core.models import ClientRequest, Project
from app.core.deployment import DeploymentExecutor
from app.core.orchestrator import Orchestrator
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class FakeLLMReasoning:
    """Deterministic reasoning stub for orchestrator regression tests."""

    def analyze(self, **kwargs):
        return SimpleNamespace(
            success=True,
            reasoning_summary="Test reasoning.",
            recommended_actions=[],
            required_capabilities=[],
            risks=[],
            missing_information=[],
            error=None,
        )


class OrchestratorPipelineTests(unittest.TestCase):
    """Verify that the central orchestrator connects the pipeline stages."""

    def test_orchestrator_accepts_explicit_deployment_executor(self):
        state = EngineState()
        memory = ProjectMemory()
        executor = DeploymentExecutor(state=state, dry_run=False)
        orchestrator = Orchestrator(
            state=state,
            project_memory=memory,
            llm_reasoning=FakeLLMReasoning(),
            deployment_executor=executor,
        )
        self.assertIs(orchestrator.deployment_executor, executor)

    def test_domain_requirements_reach_architecture(self):
        """Domain requirements must reach the architecture agent."""

        from app.agents.architect import ArchitectAgent
        from app.agents.classifier import ClassifierAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request=(
                "Create a Figma automation workflow that generates "
                "mobile app screens from client requirements."
            ),
            client_name="Figma Test Client",
            source="domain_requirements_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()

        assessment = requirements_agent.analyze(request)

        classification = classifier_agent.classify(
            request,
            assessment,
        )

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        self.assertIsNotNone(architecture)

        self.assertTrue(
            any(
                "requirements assessment" in item.lower()
                for item in architecture.assumptions
            )
        )

        self.assertTrue(
            any(
                "figma_automation" in item
                for item in architecture.assumptions
            )
        )

    def test_graphic_design_reaches_distinctive_architecture(self):
        """Graphic Design must produce distinctive, project-specific architecture."""

        from app.agents.architect import ArchitectAgent
        from app.agents.classifier import ClassifierAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request=(
                "Create a distinctive promotional flyer and logo for Gidi Real Estate."
            ),
            client_name="Graphic Design Distinctiveness Test Client",
            source="graphic_design_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()

        assessment = requirements_agent.analyze(request)

        classification = classifier_agent.classify(
            request,
            assessment,
        )

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        self.assertIsNotNone(architecture)

        self.assertTrue(
            any(
                "project-specific" in item.lower()
                or "originality" in item.lower()
                or "creative concept" in item.lower()
                for item in architecture.components
            )
        )

        self.assertTrue(
            any(
                "avoid" in item.lower()
                and (
                    "template" in item.lower()
                    or "repeated" in item.lower()
                )
                for item in architecture.workflow_steps
            )
        )

        self.assertTrue(
            any(
                "logo" in item.lower()
                and (
                    "simple" in item.lower()
                    or "memorable" in item.lower()
                )
                for item in architecture.workflow_steps
            )
        )

        self.assertTrue(
            any(
                "distinctiveness" in item.lower()
                or "anti-template" in item.lower()
                for item in architecture.components
            )
        )

        self.assertTrue(
            any(
                "distinctiveness" in item.lower()
                or "anti-template" in item.lower()
                for item in architecture.data_flow
            )
        )

    def test_graphic_design_intents_survive_orchestrator_classification(self):
        """Orchestrator classification must preserve Graphic Design intents."""

        from app.agents.classifier import ClassifierAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request=(
                "Create an Instagram marketing creative and logo "
                "for a real estate company."
            ),
            client_name="Graphic Design Orchestrator Intent Test Client",
            source="graphic_design_intent_orchestrator_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()

        assessment = requirements_agent.analyze(request)
        classification = classifier_agent.classify(
            request,
            assessment,
        )

        self.assertIn(
            "graphic_design",
            classification.required_capabilities,
        )

        self.assertEqual(
            classification.design_intents,
            ["social_media_creative", "marketing_creative", "logo"],
        )

        self.assertEqual(
            classification.design_intents,
            list(classification.design_intents),
        )

    def test_web_design_reaches_architecture(self):
        """Web Design requirements must produce website-specific architecture."""

        from app.agents.architect import ArchitectAgent
        from app.agents.classifier import ClassifierAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request=(
                "Design a professional website for a real estate company."
            ),
            client_name="Web Design Test Client",
            source="web_design_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()

        assessment = requirements_agent.analyze(request)

        classification = classifier_agent.classify(
            request,
            assessment,
        )

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        self.assertIsNotNone(architecture)

        self.assertTrue(
            any(
                "website" in item.lower()
                for item in architecture.components
            )
        )

        self.assertTrue(
            any(
                "sitemap" in item.lower()
                or "information architecture" in item.lower()
                for item in architecture.workflow_steps
            )
        )

        self.assertTrue(
            any(
                "responsive" in item.lower()
                or "accessibility" in item.lower()
                for item in architecture.workflow_steps
            )
        )

        self.assertTrue(
            any(
                "website" in item.lower()
                for item in architecture.data_flow
            )
        )

    def test_ui_ux_design_specification_reaches_orchestrator(self):
        """UI/UX requests must produce the specialized design specification."""

        from app.agents.classifier import ClassifierAgent
        from app.agents.design_specification import UIDesignSpecificationAgent
        from app.agents.requirements import RequirementsAgent
        from app.agents.architect import ArchitectAgent

        request = ClientRequest(
            raw_request="Redesign the customer portal UX.",
            client_name="UI/UX Specification Test Client",
            source="ui_ux_specification_orchestrator_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()
        specification_agent = UIDesignSpecificationAgent()

        assessment = requirements_agent.analyze(request)

        classification = classifier_agent.classify(
            request,
            assessment,
        )

        self.assertIn("ui_ux_design", classification.categories)
        self.assertEqual(
            classification.design_intents,
            ["redesign"],
        )

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
            classification.design_intents,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        specification = specification_agent.generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
        )

        self.assertIsNotNone(specification)
        self.assertEqual(
            specification.project_context,
            request.raw_request,
        )
        self.assertIn(
            "redesign",
            specification.intent_outputs,
        )
        self.assertTrue(
            any(
                "existing experience audit" in item.lower()
                for item in specification.intent_outputs["redesign"]
            )
        )

    def test_non_ui_ux_request_does_not_require_design_specification(self):
        """Non-UI/UX requests must not activate the UI/UX design specification."""

        from app.agents.classifier import ClassifierAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request="Create a dashboard data analysis report.",
            client_name="Data Analysis Specification Test Client",
            source="ui_ux_specification_negative_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()

        assessment = requirements_agent.analyze(request)

        classification = classifier_agent.classify(
            request,
            assessment,
        )

        self.assertIn(
            "data_analysis",
            classification.categories,
        )
        self.assertNotIn(
            "ui_ux_design",
            classification.categories,
        )
        self.assertEqual(
            classification.design_intents,
            [],
        )

    def test_deployment_readiness_persists(self):
        """Deployment readiness must survive project persistence."""

        memory = ProjectMemory()
        project = __import__("app.core.models", fromlist=["Project"]).Project(
            project_id="readiness-persistence-test",
            client_name="Test Client",
        )

        project.deployment_readiness = {
            "client_acceptance": True,
            "provider_configuration": True,
            "secure_credentials": False,
        }

        memory.save_project(project)

        loaded = memory.load_project_object(project.project_id)

        self.assertIsNotNone(loaded)
        self.assertEqual(
            loaded.deployment_readiness,
            project.deployment_readiness,
        )


    def test_pipeline_blocks_when_upgrade_has_no_executable_implementation(self):
        """An upgrade must not make a metadata-only capability executable."""

        state = EngineState()
        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        memory = ProjectMemory(base_dir=temp_dir.name)
        orchestrator = Orchestrator(
            state=state,
            project_memory=memory,
        )

        required_capability = "figma_automation"

        class FakeAuditor:
            def __init__(self):
                self.calls = 0

            def audit(self, capabilities):
                self.calls += 1
                return SimpleNamespace(
                    required_capabilities=list(capabilities),
                    missing_capabilities=[required_capability],
                    complete=False,
                )

        class FakeSelector:
            def select(self, capabilities):
                return SimpleNamespace(
                    required_capabilities=list(capabilities),
                    selected_tools=[],
                    missing_capabilities=[required_capability],
                    approval_required_tools=[],
                )

        class FakeUpgradeCoordinator:
            def __init__(self):
                self.calls = []

            def plan_upgrade(self, capability, project_context=None):
                self.calls.append((capability, project_context))
                return SimpleNamespace(
                    capability=capability,
                    status="implementation_pending",
                    decision="registered_implementation_pending",
                    ready_for_activation=False,
                )

        class FailingArchitectureAgent:
            def design(self, *args, **kwargs):
                raise AssertionError(
                    "Architecture must not run while a required capability "
                    "has no executable implementation."
                )

        fake_auditor = FakeAuditor()
        fake_selector = FakeSelector()
        fake_upgrade = FakeUpgradeCoordinator()

        orchestrator.capability_auditor = fake_auditor
        orchestrator.tool_selector = fake_selector
        orchestrator.upgrade_coordinator = fake_upgrade
        orchestrator.architect_agent = FailingArchitectureAgent()

        request = ClientRequest(
            raw_request="Build a Figma automation system for a client.",
            client_name="Regression Test",
            source="upgrade_reaudit_regression",
            provider_account_owner="engine_owner",
        )

        result = orchestrator.run_engineering_pipeline(request)

        self.assertFalse(result.success)
        self.assertEqual(result.stage, "capability_upgrade")
        self.assertIn("executable implementations", result.message)
        self.assertIn(required_capability, result.message)

        self.assertEqual(fake_auditor.calls, 2)
        self.assertEqual(len(fake_upgrade.calls), 1)
        self.assertEqual(
            fake_upgrade.calls[0][0],
            required_capability,
        )

        self.assertEqual(
            result.data["capability_audit"].missing_capabilities,
            [required_capability],
        )
        self.assertEqual(
            result.data["tool_selection"].missing_capabilities,
            [required_capability],
        )

        # Verify the blocked project can be recovered from durable storage.
        loaded = memory.load_project_object(result.project_id)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.current_stage, "capability_upgrade")

        metadata = loaded.agent_outputs["request_metadata"]
        self.assertEqual(
            metadata["raw_request"],
            request.raw_request,
        )
        self.assertEqual(metadata["client_name"], request.client_name)
        self.assertEqual(metadata["source"], request.source)
        self.assertEqual(metadata["submitted_at"], request.submitted_at)

        for key in (
            "classification",
            "objective_analysis",
            "capability_audit",
            "tool_selection",
            "upgrade_plans",
        ):
            self.assertIn(key, loaded.agent_outputs)

        self.assertEqual(
            loaded.agent_outputs["capability_audit"]["missing_capabilities"],
            [required_capability],
        )


    def test_resume_reuses_original_project_and_request(self):
        """Resume must preserve the project identity and original request."""

        temp_dir = TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        memory = ProjectMemory(base_dir=temp_dir.name)
        state = EngineState()
        orchestrator = Orchestrator(state=state, project_memory=memory)

        request_metadata = {
            "raw_request": "Build a Figma automation system for a client.",
            "client_name": "Resume Regression Client",
            "source": "resume_regression",
            "submitted_at": "2026-10-01T10:15:00+00:00",
        }
        project = Project(
            project_id="AUTO-RESUME-REGRESSION",
            client_name=request_metadata["client_name"],
            description=request_metadata["raw_request"],
            current_stage="capability_upgrade",
            status="active",
            agent_outputs={"request_metadata": request_metadata},
        )
        memory.save_project(project)

        captured = {}
        expected_result = SimpleNamespace(success=True, stage="delivery")

        def fake_pipeline(request, *, existing_project=None):
            captured["request"] = request
            captured["project"] = existing_project
            return expected_result

        orchestrator.run_engineering_pipeline = fake_pipeline

        result = orchestrator.resume_engineering_pipeline(project.project_id)

        self.assertIs(result, expected_result)
        self.assertIs(captured["project"], state.get_project())
        self.assertEqual(
            captured["project"].project_id,
            "AUTO-RESUME-REGRESSION",
        )
        self.assertEqual(
            captured["request"].raw_request,
            request_metadata["raw_request"],
        )
        self.assertEqual(
            captured["request"].client_name,
            request_metadata["client_name"],
        )
        self.assertEqual(
            captured["request"].source,
            request_metadata["source"],
        )
        self.assertEqual(
            captured["request"].submitted_at,
            request_metadata["submitted_at"],
        )

    def test_digital_marketing_specification_reaches_orchestrator(self):
        """Digital Marketing requests must produce the specialized marketing specification."""
        from app.agents.architect import ArchitectAgent
        from app.agents.classifier import ClassifierAgent
        from app.agents.marketing_specification import MarketingSpecificationAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request="Create a digital marketing strategy for a fintech product.",
            client_name="Digital Marketing Specification Test Client",
            source="digital_marketing_specification_orchestrator_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()
        specification_agent = MarketingSpecificationAgent()

        assessment = requirements_agent.analyze(request)

        classification = classifier_agent.classify(
            request,
            assessment,
        )

        self.assertIn("digital_marketing", classification.categories)
        self.assertEqual(
            classification.design_intents,
            ["strategy"],
        )

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
            classification.design_intents,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        specification = specification_agent.generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
        )

        self.assertIsNotNone(specification)
        self.assertEqual(
            specification.project_context,
            request.raw_request,
        )
        self.assertIn(
            "strategy",
            specification.intent_outputs,
        )
        self.assertTrue(
            specification.marketing_objectives
        )

    def test_interior_design_specification_reaches_orchestrator(self):
        """Interior Design requests must produce the specialized interior specification."""
        from app.agents.architect import ArchitectAgent
        from app.agents.classifier import ClassifierAgent
        from app.agents.interior_specification import InteriorDesignSpecificationAgent
        from app.agents.requirements import RequirementsAgent

        request = ClientRequest(
            raw_request="Design my living room with a modern warm atmosphere.",
            client_name="Interior Design Specification Test Client",
            source="interior_design_specification_orchestrator_regression",
        )

        requirements_agent = RequirementsAgent()
        classifier_agent = ClassifierAgent()
        architect_agent = ArchitectAgent()
        specification_agent = InteriorDesignSpecificationAgent()

        assessment = requirements_agent.analyze(request)
        classification = classifier_agent.classify(
            request,
            assessment,
        )

        self.assertIn("interior_design", classification.categories)
        self.assertIn("living_room", classification.design_intents)

        assessment = requirements_agent.enrich_for_classification(
            assessment,
            classification.categories,
            classification.design_intents,
        )

        architecture = architect_agent.design(
            request,
            classification,
            assessment,
        )

        specification = specification_agent.generate(
            request=request,
            classification=classification,
            assessment=assessment,
            architecture=architecture,
        )

        self.assertIsNotNone(specification)
        self.assertEqual(
            specification.project_context,
            request.raw_request,
        )
        self.assertIn(
            "living_room",
            specification.intent_outputs,
        )
        self.assertIn(
            "mood_board",
            specification.intent_outputs,
        )

    def test_digital_marketing_pipeline_completes(self):
        """A valid Digital Marketing request should reach the marketing handoff."""
        state = EngineState()
        memory = ProjectMemory()
        orchestrator = Orchestrator(
            state=state,
            project_memory=memory,
            llm_reasoning=FakeLLMReasoning(),
        )

        request = ClientRequest(
            raw_request=(
                "Create a digital marketing strategy for a fintech product "
                "focused on customer acquisition."
            ),
            client_name="Digital Marketing Pipeline Test Client",
            source="digital_marketing_pipeline_regression",
            provider_account_owner="engine_owner",
        )

        result = orchestrator.run_engineering_pipeline(request)

        self.assertFalse(result.success)
        self.assertIn("external-platform execution", result.message)
        self.assertEqual(result.stage, "delivery")
        self.assertIsNotNone(result.project_id)

        self.assertIn("request", result.data)
        self.assertIn("requirements", result.data)
        self.assertIn("classification", result.data)
        self.assertIn("capability_audit", result.data)
        self.assertIn("architecture", result.data)
        self.assertIn("marketing_specification", result.data)
        self.assertIn("qa_plan", result.data)
        self.assertIn("documentation", result.data)
        self.assertIn("delivery", result.data)
        self.assertEqual(
            result.data["client_artifact_export"]["status"],
            "exported",
        )
        self.assertGreater(
            result.data["client_artifact_export"]["artifact_count"],
            0,
        )

        project = state.get_project()

        self.assertIsNotNone(project)
        self.assertEqual(project.project_id, result.project_id)
        self.assertEqual(project.current_stage, "delivery")
        self.assertEqual(
            project.status,
            "awaiting_service_execution",
        )
        self.assertEqual(
            project.agent_outputs["service_execution"]["status"],
            "awaiting_external_execution",
        )
        self.assertIn("classification", project.agent_outputs)
        self.assertTrue(project.architecture)
        self.assertIn("qa_plan", project.agent_outputs)
        self.assertIn("documentation", project.agent_outputs)
        self.assertIn("delivery", project.agent_outputs)

    def test_interior_design_pipeline_completes(self):
        """A valid Interior Design request should reach the interior handoff."""
        state = EngineState()
        memory = ProjectMemory()
        orchestrator = Orchestrator(
            state=state,
            project_memory=memory,
            llm_reasoning=FakeLLMReasoning(),
        )

        request = ClientRequest(
            raw_request=(
                "Design my living room with a modern warm atmosphere, "
                "including furniture, materials, lighting, and a mood board."
            ),
            client_name="Interior Design Pipeline Test Client",
            source="interior_design_pipeline_regression",
            provider_account_owner="engine_owner",
        )

        result = orchestrator.run_engineering_pipeline(request)

        self.assertFalse(result.success)
        self.assertIn("external-platform execution", result.message)
        self.assertEqual(result.stage, "delivery")
        self.assertIsNotNone(result.project_id)

        self.assertIn("request", result.data)
        self.assertIn("requirements", result.data)
        self.assertIn("classification", result.data)
        self.assertIn("capability_audit", result.data)
        self.assertIn("architecture", result.data)
        self.assertIn("interior_specification", result.data)
        self.assertIn("qa_plan", result.data)
        self.assertIn("documentation", result.data)
        self.assertIn("delivery", result.data)
        self.assertEqual(
            result.data["client_artifact_export"]["status"],
            "exported",
        )
        self.assertGreater(
            result.data["client_artifact_export"]["artifact_count"],
            0,
        )

        project = state.get_project()

        self.assertIsNotNone(project)
        self.assertEqual(project.project_id, result.project_id)
        self.assertEqual(project.current_stage, "delivery")
        self.assertEqual(
            project.status,
            "awaiting_service_execution",
        )
        self.assertEqual(
            project.agent_outputs["service_execution"]["status"],
            "awaiting_external_execution",
        )

        self.assertIn("classification", project.agent_outputs)
        self.assertTrue(project.architecture)
        self.assertIn("qa_plan", project.agent_outputs)
        self.assertIn("documentation", project.agent_outputs)
        self.assertIn("delivery", project.agent_outputs)

    def test_engineering_pipeline_completes(self):
        """A valid client request should travel through the full pipeline."""

        state = EngineState()
        memory = ProjectMemory()
        orchestrator = Orchestrator(
            state=state,
            project_memory=memory,
            llm_reasoning=FakeLLMReasoning(),
        )

        request = ClientRequest(
            raw_request=(
                "Build an automation system that receives customer requests, "
                "processes the information, sends notifications, and produces "
                "a final report."
            ),
            client_name="Test Client",
            source="regression_test",
        )

        result = orchestrator.run_engineering_pipeline(request)

        # Planning and handover artifacts are produced, but the current
        # generic workflow plan has no executable child action. The
        # orchestrator must report that honestly rather than success.
        self.assertFalse(result.success)
        self.assertFalse(result.data["execution_completed"])
        self.assertIsNotNone(result.data["execution_validation"])
        self.assertFalse(result.data["execution_validation"].passed)
        self.assertTrue(
            any("dry run" in item.lower()
                for item in result.data["execution_validation"].failures)
        )
        self.assertIsNotNone(result.data["implementation"])
        self.assertFalse(result.data["implementation"].success)
        self.assertEqual(result.stage, "delivery")
        self.assertIsNotNone(result.project_id)

        self.assertIn("request", result.data)
        self.assertIn("requirements", result.data)
        self.assertIn("classification", result.data)
        self.assertIn("capability_audit", result.data)
        self.assertIn("architecture", result.data)
        self.assertIn("workflow", result.data)
        self.assertIn("integration_plan", result.data)
        self.assertIn("qa_plan", result.data)
        self.assertIn("documentation", result.data)
        self.assertIn("client_copilot", result.data)
        self.assertIn("delivery", result.data)
        self.assertEqual(
            result.data["client_artifact_export"]["status"],
            "exported",
        )
        self.assertGreater(
            result.data["client_artifact_export"]["artifact_count"],
            0,
        )
        self.assertIn("production_readiness", result.data)
        self.assertEqual(result.data["production_readiness"].status, "BLOCKED")
        self.assertIn("deployment_authorization", result.data)
        self.assertIn("deployment_result", result.data)
        self.assertTrue(result.data["client_copilot"].current_work)
        self.assertTrue(result.data["client_copilot"].what_it_means)
        self.assertTrue(result.data["client_copilot"].next_step)

        project = state.get_project()

        self.assertIsNotNone(project)
        self.assertEqual(project.project_id, result.project_id)
        self.assertEqual(project.current_stage, "delivery")
        self.assertIn("client_copilot", project.agent_outputs)
        self.assertIn("current_work", project.agent_outputs["client_copilot"])
        self.assertIn("authorization_needed", project.agent_outputs["client_copilot"])

        self.assertIn("classification", project.agent_outputs)
        self.assertTrue(project.architecture)
        self.assertTrue(project.workflow)
        self.assertIn("qa_plan", project.agent_outputs)
        self.assertIn("documentation", project.agent_outputs)
        self.assertIn("delivery", project.agent_outputs)

        self.assertIsInstance(project.deployment_readiness, dict)
        self.assertFalse(project.deployment_readiness.get("client_acceptance", False))
        self.assertFalse(project.deployment_readiness.get("provider_configuration", False))
        self.assertFalse(project.deployment_readiness.get("secure_credentials", False))


    def test_orchestrator_executes_mapped_local_workflow_action_once(self):
        """Client intake must reach one real local action, QA planning, and gated delivery."""
        from app.core.execution_planner import ExecutionPlanner
        from app.core.implementation import ImplementationEngine
        from app.tools.executor import ToolExecutor
        from app.tools.implementations.foundational import execute_workflow_engine
        from app.tools.registry import ToolDefinition, ToolRegistry
        from app.tools.selector import ToolSelector
        from app.upgrade.capability_audit import CapabilityAuditor

        state = EngineState()
        with TemporaryDirectory() as temp_dir:
            memory = ProjectMemory(base_dir=temp_dir)
            orchestrator = Orchestrator(
                state=state,
                project_memory=memory,
                llm_reasoning=FakeLLMReasoning(),
            )

            registry = ToolRegistry()
            registry.register(ToolDefinition(
                name="workflow_engine",
                description="Controlled workflow controller",
                category="automation",
                capabilities=["workflow_engine", "workflow_automation"],
                metadata={
                    "execution_status": "local_native",
                    "backend": "controlled_registered_tools",
                    "production_ready": "true",
                },
            ))
            registry.register(ToolDefinition(
                name="local_task",
                description="Safe local integration-test action",
                category="test",
                capabilities=["test_local_action"],
                metadata={
                    "execution_status": "local_native",
                    "backend": "test",
                    "production_ready": "true",
                },
            ))

            executor = ToolExecutor(registry=registry)
            calls = []
            executor.register_implementation(
                "workflow_engine",
                lambda **kwargs: execute_workflow_engine(
                    _executor=executor,
                    **kwargs,
                ),
            )
            executor.register_implementation(
                "local_task",
                lambda **kwargs: (
                    calls.append(kwargs["execution_context"]["project_id"])
                    or {"success": True, "result": "local action completed"}
                ),
            )

            orchestrator.tool_selector = ToolSelector(
                registry=registry,
                executor=executor,
            )
            orchestrator.capability_auditor = CapabilityAuditor(
                registry=registry,
                executor=executor,
            )
            orchestrator.execution_planner = ExecutionPlanner(
                state=state,
                registry=registry,
            )
            orchestrator.implementation_engine = ImplementationEngine(
                state=state,
                project_memory=memory,
                tool_executor_instance=executor,
            )

            original_classify = orchestrator.classifier_agent.classify

            def classify_with_test_action(request, assessment):
                classification = original_classify(request, assessment)
                classification.required_capabilities = [
                    "workflow_engine",
                    "test_local_action",
                ]
                return classification

            orchestrator.classifier_agent.classify = classify_with_test_action
            orchestrator.objective_capability_analyzer.analyze = (
                lambda *args, **kwargs: SimpleNamespace(
                    required_capabilities=[]
                )
            )

            result = orchestrator.run_engineering_pipeline(
                ClientRequest(
                    raw_request=(
                        "Build a workflow automation that completes a safe local task."
                    ),
                    client_name="Local Workflow Integration Test",
                    source="orchestrator_workflow_integration",
                ),
                execute_workflows=True,
            )

            self.assertTrue(result.success, result.message)
            self.assertTrue(result.data["execution_completed"])
            self.assertTrue(result.data["implementation"].success)
            self.assertEqual(result.data["implementation"].status, "IMPLEMENTED")
            self.assertTrue(result.data["execution_validation"].passed)
            self.assertEqual(
                result.data["execution_validation"].verified_steps,
                ["Execute local_task 1"],
            )
            self.assertEqual(calls, [result.project_id])

            workflow_actions = [
                step for step in result.data["workflow"].steps
                if step.tool_name == "local_task"
            ]
            self.assertEqual(len(workflow_actions), 1)
            self.assertEqual(
                result.data["implementation"].implemented_tools,
                ["workflow_engine"],
            )

            self.assertIn("qa_plan", result.data)
            self.assertIn("delivery", result.data)
            self.assertEqual(
                result.data["client_artifact_export"]["status"],
                "exported",
            )
            self.assertGreater(
                result.data["client_artifact_export"]["artifact_count"],
                0,
            )
            self.assertIsNotNone(result.data["production_readiness"])
            self.assertEqual(
                result.data["production_readiness"].status,
                "BLOCKED",
            )
            failed_checks = result.data["production_readiness"].failed_checks
            self.assertIn("QA validation passed", failed_checks)
            self.assertIn("Client acceptance", failed_checks)

    def test_data_analysis_request_waits_for_dataset_instead_of_running_empty_tool(self):
            with TemporaryDirectory() as temp_dir:
                orchestrator = Orchestrator(
                    state=EngineState(),
                    project_memory=ProjectMemory(base_dir=temp_dir),
                    llm_reasoning=FakeLLMReasoning(),
                )
                result = orchestrator.run_engineering_pipeline(
                    ClientRequest(
                        raw_request="Perform data analysis on our sales dataset.",
                        client_name="Analytics Client",
                    )
                )
    
                self.assertFalse(result.success)
                self.assertEqual(result.stage, "requirements")
                self.assertEqual(result.data["missing_input"], "structured_dataset")
                project = orchestrator.state.get_project()
                self.assertEqual(
                    project.agent_outputs["data_analysis"]["status"],
                    "awaiting_input",
                )
    
    
    def test_supplied_dataset_runs_through_orchestrator_analysis_pipeline(self):
        data = [
            {"period": "2025-03-01", "sales": 200},
            {"period": "2025-01-01", "sales": 100},
            {"period": "2025-02-01", "sales": 150},
        ]
        with TemporaryDirectory() as temp_dir:
            orchestrator = Orchestrator(
                state=EngineState(),
                project_memory=ProjectMemory(base_dir=temp_dir),
                llm_reasoning=FakeLLMReasoning(),
            )
            result = orchestrator.run_engineering_pipeline(
                ClientRequest(
                    raw_request="Perform data analysis and show the sales trend.",
                    client_name="Analytics Client",
                    data=data,
                )
            )

            self.assertTrue(result.success, result.message)
            analysis = result.data["data_analysis_result"]
            self.assertTrue(analysis.success)
            trend = next(
                item["result"]
                for item in analysis.results
                if item["operation"] == "trend"
            )
            self.assertEqual(trend["first_value"], 100)
            self.assertEqual(trend["last_value"], 200)
            self.assertNotIn(
                "data_analysis",
                result.data["implementation"].implemented_tools,
            )

            saved_project = orchestrator.project_memory.load_project_object(
                result.project_id
            )
            saved_analysis = saved_project.agent_outputs["data_analysis"]
            self.assertEqual(saved_analysis["status"], "completed")
            self.assertEqual(saved_analysis["input_row_count"], 3)
            self.assertNotIn("rows", saved_analysis)
            self.assertNotIn("data", saved_analysis)




    def test_csv_upload_flows_through_orchestrator_into_analysis(self):
        csv_content = (
            "period,sales\n"
            "2025-03-01,180\n"
            "2025-01-01,100\n"
            "2025-02-01,140\n"
        )
        with TemporaryDirectory() as temp_dir:
            orchestrator = Orchestrator(
                state=EngineState(),
                project_memory=ProjectMemory(base_dir=temp_dir),
                llm_reasoning=FakeLLMReasoning(),
            )
            result = orchestrator.run_engineering_pipeline(
                ClientRequest(
                    raw_request="Perform data analysis, clean duplicate rows from the dataset, and show the sales trend.",
                    client_name="Analytics Client",
                    data_content=csv_content,
                    data_format="csv",
                )
            )

            self.assertTrue(result.success, result.message)
            analysis = result.data["data_analysis_result"]
            trend = next(
                item["result"]
                for item in analysis.results
                if item["operation"] == "trend"
            )
            self.assertEqual(trend["first_value"], 100)
            self.assertEqual(trend["last_value"], 180)
            self.assertEqual(trend["point_count"], 3)
            report = result.data["data_analysis_report"]
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["source_row_count"], 3)
            self.assertNotIn("data", report["steps"][0]["result"])
            self.assertTrue(result.data["data_analysis_report_json"].startswith("{"))
            exported_names = {
                item["filename"]
                for item in result.data["client_artifact_export"]["files"]
            }
            self.assertIn("cleaned-data.csv", exported_names)

if __name__ == "__main__":
    unittest.main()
