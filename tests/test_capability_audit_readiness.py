"""Tests for callable versus production-ready capability auditing."""

import unittest

from app.tools.executor import ToolExecutor
from app.tools.registry import ToolDefinition, ToolRegistry
from app.upgrade.capability_audit import CapabilityAuditor


class CapabilityAuditReadinessTests(unittest.TestCase):
    def setUp(self):
        self.registry = ToolRegistry()
        self.executor = ToolExecutor(registry=self.registry)
        self.auditor = CapabilityAuditor(
            registry=self.registry,
            executor=self.executor,
        )

    def register(self, name, capability, metadata=None):
        self.registry.register(ToolDefinition(
            name=name,
            description=name,
            category="test",
            capabilities=[capability],
            metadata=metadata or {},
        ))
        self.executor.register_implementation(name, lambda **kwargs: {"ok": True})

    def test_simulated_tool_is_callable_but_not_production_ready(self):
        self.register("database", "database", {
            "execution_status": "simulated",
            "backend": "local_reference",
            "production_ready": "false",
        })
        result = self.auditor.audit(["database"])
        self.assertTrue(result.complete)
        self.assertFalse(result.production_complete)
        self.assertEqual(result.available_capabilities, ["database"])
        self.assertEqual(result.simulated_capabilities, ["database"])
        self.assertEqual(result.production_missing_capabilities, ["database"])
        self.assertEqual(result.matches[0].execution_status, "simulated")
        self.assertFalse(result.matches[0].production_ready)

    def test_explicitly_verified_provider_is_production_ready(self):
        self.register("live_crm", "crm", {
            "execution_status": "provider_connected",
            "production_ready": "true",
        })
        result = self.auditor.audit(["crm"])
        self.assertTrue(result.complete)
        self.assertTrue(result.production_complete)
        self.assertEqual(result.production_ready_capabilities, ["crm"])

    def test_local_only_adapter_is_distinguished_from_simulation(self):
        self.register("webhook", "webhook", {
            "execution_status": "local_only",
            "backend": "local_validator",
            "production_ready": "false",
        })
        result = self.auditor.audit(["webhook"])
        self.assertTrue(result.complete)
        self.assertFalse(result.production_complete)
        self.assertEqual(result.local_only_capabilities, ["webhook"])
        self.assertEqual(result.simulated_capabilities, [])
        self.assertEqual(result.matches[0].execution_status, "local_only")
        self.assertEqual(result.matches[0].local_only_tools, ["webhook"])
        self.assertEqual(result.matches[0].unverified_tools, [])

    def test_provider_unconfigured_adapter_is_reported_separately(self):
        self.register("email", "email", {
            "execution_status": "provider_unconfigured",
            "backend": "smtp",
            "production_ready": "false",
        })
        result = self.auditor.audit(["email"])
        self.assertTrue(result.complete)
        self.assertFalse(result.production_complete)
        self.assertEqual(result.provider_unconfigured_capabilities, ["email"])
        self.assertEqual(result.matches[0].execution_status, "provider_unconfigured")
        self.assertEqual(result.matches[0].provider_unconfigured_tools, ["email"])
        self.assertEqual(result.matches[0].unverified_tools, [])

    def test_callable_without_verification_is_not_assumed_production_ready(self):
        self.register("custom_tool", "custom")
        result = self.auditor.audit(["custom"])
        self.assertTrue(result.complete)
        self.assertFalse(result.production_complete)
        self.assertEqual(result.unverified_capabilities, ["custom"])
        self.assertEqual(result.matches[0].execution_status, "callable_unverified")

    def test_missing_tool_is_missing_and_not_production_ready(self):
        result = self.auditor.audit(["missing"])
        self.assertFalse(result.complete)
        self.assertFalse(result.production_complete)
        self.assertEqual(result.missing_capabilities, ["missing"])
        self.assertEqual(result.production_missing_capabilities, ["missing"])

    def test_verified_local_native_tool_is_production_ready_for_local_work(self):
        self.register("document_processor", "document_processor", {
            "execution_status": "local_native",
            "backend": "local",
            "production_ready": "true",
        })
        result = self.auditor.audit(["document_processor"])
        self.assertTrue(result.production_complete)
        self.assertEqual(result.production_ready_capabilities, ["document_processor"])

    def test_internal_specialist_is_recognized_as_a_real_capability(self):
        result = self.auditor.audit(["ui_ux_design"])
        self.assertTrue(result.complete)
        self.assertTrue(result.production_complete)
        self.assertEqual(result.matches[0].execution_status, "internal_specialist")
        self.assertTrue(result.matches[0].production_ready)


if __name__ == "__main__":
    unittest.main()
