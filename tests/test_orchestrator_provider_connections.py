import unittest
from tempfile import TemporaryDirectory

from app.core.models import Project
from app.core.orchestrator import Orchestrator
from app.core.provider_connections import (
    ProviderAdapterProfile,
    ProviderConnection,
)
from app.core.state import EngineState
from app.memory.project_memory import ProjectMemory


class OrchestratorProviderConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.memory = ProjectMemory(base_dir=self.temp_dir.name)
        from app.core.provider_connections import ProviderConnectionRegistry
        self.orchestrator = Orchestrator(
            state=EngineState(),
            project_memory=self.memory,
            provider_connection_registry=ProviderConnectionRegistry(
                credential_resolver=lambda secret_ref: {"token": "test-secret"}
            ),
        )
        self.project = Project(
            project_id="provider-resolution-test",
            client_name="Provider Resolution Test Client",
            title="Provider resolution test",
        )
        self.orchestrator.initialize_project(self.project)
        self.orchestrator.register_provider_adapter(
            ProviderAdapterProfile(
                provider="figma",
                adapter_id="figma_api_v1",
                implementation_ref="app.integrations.figma.FigmaAdapter",
                capabilities=["ui_ux_design"],
                operations=["create_design"],
                execution_methods=["api"],
                required_scopes=["file_content:write"],
                production_ready=True,
            ),
            executor=lambda connection, credentials, operation, arguments: {
                "success": True,
                "provider": connection.provider,
                "operation": operation,
                "execution_reference": "figma-job-456",
            },
        )

    def _connection(self, owner):
        return ProviderConnection(
            connection_id=f"figma-{owner}",
            provider="figma",
            owner=owner,
            account_ref=f"{owner}-account",
            auth_method="oauth2",
            execution_method="api",
            granted_scopes=["file_content:write"],
            secret_ref=f"secret-manager://figma/{owner}",
        )

    def test_resolution_uses_explicit_client_account_and_persists_result(self):
        self.orchestrator.register_provider_connection(
            self._connection("engine_owner")
        )
        self.orchestrator.register_provider_connection(
            self._connection("client")
        )

        result = self.orchestrator.resolve_project_provider_execution(
            self.project.project_id,
            provider="figma",
            capability="ui_ux_design",
            operation="create_design",
            account_owner="client",
            requested_by="client",
            purpose="Create the approved design in the client's workspace",
        )

        self.assertEqual(result.status, "ready")
        self.assertEqual(result.account_owner, "client")
        self.assertEqual(result.connection_id, "figma-client")

        saved = self.memory.load_project_object(self.project.project_id)
        records = saved.agent_outputs["provider_execution_resolutions"]
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["status"], "ready")
        self.assertEqual(records[0]["account_owner"], "client")
        self.assertNotIn("secret_ref", str(saved.agent_outputs))

    def test_missing_client_connection_persists_authorization_request(self):
        result = self.orchestrator.resolve_project_provider_execution(
            self.project.project_id,
            provider="figma",
            capability="ui_ux_design",
            operation="create_design",
            account_owner="client",
            requested_by="client",
            purpose="Authorize the client's Figma workspace",
        )

        self.assertEqual(result.status, "authorization_required")
        saved = self.memory.load_project_object(self.project.project_id)
        request = saved.agent_outputs["provider_authorization_requests"][-1]
        self.assertEqual(request["account_owner"], "client")
        self.assertEqual(request["requested_by"], "client")
        self.assertEqual(request["missing_scopes"], ["file_content:write"])

    def test_project_request_owner_is_used_when_resolution_owner_is_omitted(self):
        self.orchestrator.register_provider_connection(self._connection("client"))
        self.project.agent_outputs["request_metadata"] = {
            "provider_account_owner": "client"
        }
        self.memory.save_project(self.project)

        result = self.orchestrator.resolve_project_provider_execution(
            self.project.project_id,
            provider="figma",
            capability="ui_ux_design",
            operation="create_design",
            purpose="Create the approved design in the client's workspace",
        )

        self.assertEqual(result.status, "ready")
        self.assertEqual(result.account_owner, "client")
        self.assertEqual(result.connection_id, "figma-client")

    def test_resolution_rejects_missing_account_owner_without_fallback(self):
        with self.assertRaisesRegex(ValueError, "explicitly selected"):
            self.orchestrator.resolve_project_provider_execution(
                self.project.project_id,
                provider="figma",
                capability="ui_ux_design",
                operation="create_design",
                purpose="Create the approved design",
            )

    def test_requirements_ask_for_provider_account_owner_when_not_selected(self):
        from app.agents.requirements import RequirementsAgent
        from app.core.models import ClientRequest

        agent = RequirementsAgent()
        request = ClientRequest(
            raw_request="Create a UI/UX design in Figma.",
            client_name="Requirements Test Client",
        )
        assessment = agent.analyze(request)
        assessment = agent.enrich_for_classification(
            assessment,
            ["ui_ux_design"],
            ["web_app"],
        )

        self.assertIn("provider_account_owner", assessment.missing_information)
        self.assertTrue(
            any("Auto Engine owner's account" in q for q in assessment.questions_for_client)
        )

    def test_pipeline_stops_before_specialist_work_when_account_owner_is_missing(self):
        from unittest.mock import patch
        from app.agents.classifier import ProjectClassification
        from app.core.models import ClientRequest

        request = ClientRequest(
            raw_request="Create a UI/UX design for a customer portal.",
            client_name="Requirements Gate Test Client",
        )
        classification = ProjectClassification(
            categories=["ui_ux_design"],
            required_capabilities=[],
            design_intents=["web_app"],
        )
        with patch.object(
            self.orchestrator.classifier_agent,
            "classify",
            return_value=classification,
        ):
            result = self.orchestrator.run_engineering_pipeline(request)

        self.assertFalse(result.success)
        self.assertEqual(result.stage, "requirements")
        self.assertEqual(result.data["missing_input"], "provider_account_owner")
        saved = self.memory.load_project_object(result.project_id)
        self.assertEqual(saved.current_stage, "requirements")
        self.assertNotIn("design_specification", saved.agent_outputs)
        self.assertIn(
            "provider_account_owner",
            saved.agent_outputs["requirements_assessment"]["missing_information"],
        )

    def test_requirements_accept_explicit_provider_account_owner(self):
        from app.agents.requirements import RequirementsAgent
        from app.core.models import ClientRequest

        agent = RequirementsAgent()
        request = ClientRequest(
            raw_request="Create a UI/UX design in Figma.",
            client_name="Requirements Test Client",
            provider_account_owner="client",
        )
        assessment = agent.analyze(request)
        assessment = agent.enrich_for_classification(
            assessment,
            ["ui_ux_design"],
            ["web_app"],
            provider_account_owner=request.provider_account_owner,
        )

        self.assertNotIn("provider_account_owner", assessment.missing_information)
        self.assertIn(
            "Provider account owner selected: client.",
            assessment.known_requirements,
        )

    def test_unknown_provider_is_recorded_as_unavailable_not_connected(self):
        result = self.orchestrator.resolve_project_provider_execution(
            self.project.project_id,
            provider="coohom",
            capability="interior_design",
            operation="render",
            account_owner="engine_owner",
            purpose="Render the approved interior design",
        )

        self.assertEqual(result.status, "provider_unavailable")
        saved = self.memory.load_project_object(self.project.project_id)
        self.assertEqual(
            saved.agent_outputs["provider_execution_resolutions"][-1]["status"],
            "provider_unavailable",
        )

    def test_project_provider_execution_invokes_only_the_resolved_connection(self):
        self.orchestrator.register_provider_connection(self._connection("client"))
        result = self.orchestrator.execute_project_provider_operation(
            self.project.project_id,
            provider="figma", capability="ui_ux_design", operation="create_design",
            account_owner="client", requested_by="client",
            purpose="Create approved design in client's workspace",
            arguments={"design_name": "Approved portal"},
        )
        self.assertEqual(result["status"], "executed")
        self.assertEqual(result["account_owner"], "client")
        self.assertEqual(result["connection_id"], "figma-client")
        self.assertNotIn("test-secret", str(result))
        saved = self.memory.load_project_object(self.project.project_id)
        self.assertEqual(saved.agent_outputs["provider_execution_results"][-1], result)
        self.assertNotIn("design_name", str(saved.agent_outputs))
        self.assertNotIn("secret-manager://", str(saved.agent_outputs))


if __name__ == "__main__":
    unittest.main()
