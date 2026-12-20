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
        self.orchestrator = Orchestrator(
            state=EngineState(),
            project_memory=self.memory,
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
            )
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


if __name__ == "__main__":
    unittest.main()
