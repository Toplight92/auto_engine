import unittest

from app.core.client_runtime import build_client_runtime_manifest


class ClientRuntimeManifestTests(unittest.TestCase):
    def test_manifest_defines_independent_client_owned_runtime(self):
        manifest = build_client_runtime_manifest(
            project_id="AUTO-123",
            client_name="Example Ltd",
            required_capabilities=["database", "workflow_engine"],
            integrations=[{"system": "HubSpot"}],
        )
        self.assertEqual(manifest["deployment"]["status"], "not_deployed")
        self.assertFalse(manifest["deployment"]["provisioning_implemented"])
        self.assertFalse(manifest["ownership"]["auto_engine_dependency_after_handover"])
        self.assertEqual(manifest["tenant_namespace"], "auto-123")
        self.assertEqual(manifest["integrations"], ["HubSpot"])
        self.assertTrue(manifest["isolation"]["application_instance_per_client"])
        self.assertTrue(manifest["operations"]["background_jobs_run_without_auto_engine"])
        self.assertFalse(manifest["secrets"]["store_secret_values_in_manifest"])

    def test_scheduled_workflow_gets_client_owned_scheduler_service(self):
        manifest = build_client_runtime_manifest(
            project_id="client-2",
            client_name="Client Two",
            workflow_trigger="Recurring schedule every day",
        )
        services = {item["name"] for item in manifest["runtime_services"]}
        self.assertIn("client_scheduler", services)

    def test_non_scheduled_workflow_does_not_require_scheduler(self):
        manifest = build_client_runtime_manifest(
            project_id="client-3",
            client_name="Client Three",
            workflow_trigger="Manual request",
        )
        services = {item["name"] for item in manifest["runtime_services"]}
        self.assertNotIn("client_scheduler", services)

    def test_rejects_empty_project_id(self):
        with self.assertRaises(ValueError):
            build_client_runtime_manifest(project_id="", client_name="Client")

    def test_manifest_never_copies_integration_credentials(self):
        manifest = build_client_runtime_manifest(
            project_id="client-4",
            client_name="Client Four",
            integrations=[{"system": "CRM", "token": "do-not-copy-this"}],
        )
        self.assertNotIn("do-not-copy-this", repr(manifest))


if __name__ == "__main__":
    unittest.main()
