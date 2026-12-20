"""Tests for the HubSpot CRM provider adapter and readiness lifecycle."""

import json
import os
import unittest
from unittest.mock import patch

from app.tools.executor import ToolApproval, ToolExecutor
from app.tools.implementations.hubspot_crm import (
    CONTACTS_PATH,
    HUBSPOT_API,
    execute_hubspot_crm,
)
from app.tools.registry import ToolDefinition, ToolRegistry
from app.tools.implementations.foundational import register_foundational_implementations
from app.upgrade.capability_audit import CapabilityAuditor


class HubSpotCRMAdapterTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(
            os.environ,
            {"AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN": "test-private-app-token"},
            clear=False,
        )
        self.env.start()
        self.http = patch("app.tools.implementations.hubspot_crm.http_api")
        self.http_api = self.http.start()
        self.addCleanup(self.env.stop)
        self.addCleanup(self.http.stop)

    def response(self, data=None, status_code=200):
        return {
            "success": True,
            "status_code": status_code,
            "body": json.dumps(data or {"results": []}),
        }

    def test_connection_check_uses_fixed_https_hubspot_endpoint(self):
        self.http_api.return_value = self.response({"results": []})
        result = execute_hubspot_crm(operation="test_connection")
        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "verified")
        self.assertTrue(result["provider_contacted"])
        args, kwargs = self.http_api.call_args
        self.assertEqual(args[0], HUBSPOT_API + CONTACTS_PATH + "?limit=1")
        self.assertEqual(kwargs["method"], "GET")
        self.assertEqual(
            kwargs["headers"]["Authorization"],
            "Bearer test-private-app-token",
        )

    def test_create_contact_posts_only_properties(self):
        self.http_api.return_value = self.response({"id": "123"})
        result = execute_hubspot_crm(
            operation="create_contact",
            properties={"email": "client@example.com", "firstname": "Ada"},
        )
        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "created")
        self.assertEqual(self.http_api.call_args.kwargs["method"], "POST")
        self.assertEqual(
            json.loads(self.http_api.call_args.kwargs["body"]),
            {"properties": {"email": "client@example.com", "firstname": "Ada"}},
        )

    def test_get_and_update_contact_encode_identifier(self):
        self.http_api.return_value = self.response({"id": "abc"})
        fetched = execute_hubspot_crm(operation="get_contact", contact_id="abc/../1")
        self.assertTrue(fetched["success"])
        self.assertTrue(self.http_api.call_args.args[0].endswith("/abc%2F..%2F1"))

        updated = execute_hubspot_crm(
            operation="update_contact",
            contact_id="123",
            properties={"lastname": "Lovelace"},
        )
        self.assertTrue(updated["success"])
        self.assertEqual(self.http_api.call_args.kwargs["method"], "PATCH")

    def test_list_contacts_validates_limit_and_supports_cursor(self):
        self.http_api.return_value = self.response({"results": []})
        result = execute_hubspot_crm(operation="list_contacts", limit=50, after="cursor-1")
        self.assertTrue(result["success"])
        self.assertIn("limit=50", self.http_api.call_args.args[0])
        self.assertIn("after=cursor-1", self.http_api.call_args.args[0])

        self.http_api.reset_mock()
        invalid = execute_hubspot_crm(operation="list_contacts", limit=101)
        self.assertFalse(invalid["success"])
        self.http_api.assert_not_called()

    def test_invalid_write_payload_never_contacts_provider(self):
        result = execute_hubspot_crm(operation="create_contact", properties={"nested": {"bad": 1}})
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "invalid_input")
        self.http_api.assert_not_called()

    def test_missing_token_does_not_contact_provider_or_leak_secret(self):
        with patch.dict(os.environ, {"AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN": ""}):
            result = execute_hubspot_crm(operation="list_contacts")
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "provider_unconfigured")
        self.assertFalse(result["provider_contacted"])
        self.assertNotIn("test-private-app-token", json.dumps(result))
        self.http_api.assert_not_called()

    def test_provider_auth_failure_is_not_reported_as_success(self):
        self.http_api.return_value = {
            "success": False,
            "status_code": 401,
            "error": "HTTP error: Unauthorized",
        }
        result = execute_hubspot_crm(operation="test_connection")
        self.assertFalse(result["success"])
        self.assertEqual(result["status"], "provider_rejected")
        self.assertTrue(result["provider_contacted"])


class HubSpotCRMReadinessTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.registry.register(ToolDefinition(
            name="database", description="db", category="data",
        ))
        self.registry.register(ToolDefinition(
            name="crm", description="HubSpot CRM", category="business",
            capabilities=["crm"], protected=True, requires_approval=True,
            metadata={
                "execution_status": "provider_unconfigured",
                "backend": "hubspot",
                "production_ready": "false",
            },
        ))
        self.registry.register(ToolDefinition(
            name="workflow_engine", description="workflow", category="automation",
        ))
        self.executor = ToolExecutor(registry=self.registry)

    def test_successful_approved_connection_check_marks_crm_ready(self):
        with patch.dict(os.environ, {"AUTO_ENGINE_HUBSPOT_ACCESS_TOKEN": "token"}):
            register_foundational_implementations(self.executor)
            tool = self.registry.get("crm")
            self.assertEqual(tool.metadata["production_ready"], "false")

            denied = self.executor.execute("crm", operation="test_connection")
            self.assertFalse(denied.success)
            self.assertTrue(denied.requires_approval)

            approval = ToolApproval(
                tool_name="crm",
                status="approved",
                approved_by="integration-admin",
                reason="Verify configured CRM provider",
            )
            with patch(
                "app.tools.implementations.hubspot_crm.http_api",
                return_value={
                    "success": True,
                    "status_code": 200,
                    "body": '{"results":[]}',
                },
            ):
                verified = self.executor.execute(
                    "crm",
                    approval=approval,
                    operation="test_connection",
                )

        self.assertTrue(verified.success)
        self.assertEqual(verified.output["status"], "verified")
        self.assertEqual(tool.metadata["execution_status"], "provider_verified")
        self.assertEqual(tool.metadata["production_ready"], "true")

        audit = CapabilityAuditor(
            registry=self.registry,
            executor=self.executor,
        ).audit(["crm"])
        self.assertTrue(audit.production_complete)
        self.assertEqual(audit.production_ready_capabilities, ["crm"])


if __name__ == "__main__":
    unittest.main()
