import unittest
from types import SimpleNamespace

from app.agents.delivery import DeliveryPackage
from app.core.production_gate import ProductionReadinessGate


class ProductionReadinessGateTests(unittest.TestCase):

    def setUp(self):
        self.gate = ProductionReadinessGate()

    def make_package(self, readiness=None):
        return DeliveryPackage(
            project_id="production-gate-test",
            client_name="Test Client",
            status="ready_for_final_review",
            completed_artifacts=[
                "request",
                "requirements",
                "classification",
                "architecture",
                "workflow",
                "integration_plan",
                "qa_plan",
                "documentation",
                "client_copilot",
            ],
            deployment_readiness=readiness or {},
        )

    def test_default_readiness_is_blocked(self):
        package = self.make_package()

        result = self.gate.evaluate(package)

        self.assertFalse(result.ready)
        self.assertEqual(result.status, "BLOCKED")

        failed_ids = {check.check_id for check in result.checks if not check.passed}

        self.assertIn("PR-003", failed_ids)
        self.assertIn("PR-004", failed_ids)
        self.assertIn("PR-005", failed_ids)
        self.assertIn("PR-006", failed_ids)

    def test_all_required_readiness_conditions_allow_ready_state(self):
        package = self.make_package(
            {
                "qa_validation": True,
                "client_acceptance": True,
                "provider_configuration": True,
                "secure_credentials": True,
                "monitoring_logging": True,
            }
        )

        result = self.gate.evaluate(package)

        self.assertTrue(result.ready)
        self.assertEqual(result.status, "READY_FOR_PRODUCTION")
        self.assertEqual(result.blocking_reasons, [])

    def test_capability_gaps_block_production_even_when_other_checks_pass(self):
        package = self.make_package(
            {
                "qa_validation": True,
                "client_acceptance": True,
                "provider_configuration": True,
                "secure_credentials": True,
                "monitoring_logging": True,
            }
        )
        capability_audit = SimpleNamespace(
            production_complete=False,
            production_missing_capabilities=["email", "database"],
        )

        result = self.gate.evaluate(
            package,
            capability_audit=capability_audit,
        )

        self.assertFalse(result.ready)
        check = next(check for check in result.checks if check.check_id == "PR-008")
        self.assertFalse(check.passed)
        self.assertIn("email", check.details)
        self.assertIn("database", check.details)

    def test_verified_capabilities_allow_capability_readiness_check(self):
        package = self.make_package(
            {
                "qa_validation": True,
                "client_acceptance": True,
                "provider_configuration": True,
                "secure_credentials": True,
                "monitoring_logging": True,
            }
        )
        capability_audit = SimpleNamespace(
            production_complete=True,
            production_missing_capabilities=[],
        )

        result = self.gate.evaluate(
            package,
            capability_audit=capability_audit,
        )

        self.assertTrue(result.ready)
        check = next(check for check in result.checks if check.check_id == "PR-008")
        self.assertTrue(check.passed)

    def test_missing_client_acceptance_blocks_gate(self):
        package = self.make_package(
            {
                "client_acceptance": False,
                "provider_configuration": True,
                "secure_credentials": True,
                "monitoring_logging": True,
            }
        )

        result = self.gate.evaluate(package)

        self.assertFalse(result.ready)
        self.assertIn("PR-003", {check.check_id for check in result.checks if not check.passed})

    def test_missing_provider_configuration_blocks_gate(self):
        package = self.make_package(
            {
                "client_acceptance": True,
                "provider_configuration": False,
                "secure_credentials": True,
                "monitoring_logging": True,
            }
        )

        result = self.gate.evaluate(package)

        self.assertFalse(result.ready)
        self.assertIn("PR-004", {check.check_id for check in result.checks if not check.passed})

    def test_missing_secure_credentials_blocks_gate(self):
        package = self.make_package(
            {
                "qa_validation": True,
                "client_acceptance": True,
                "provider_configuration": True,
                "secure_credentials": False,
                "monitoring_logging": True,
            }
        )

        result = self.gate.evaluate(package)

        self.assertFalse(result.ready)
        self.assertIn("PR-005", {check.check_id for check in result.checks if not check.passed})

    def test_missing_monitoring_logging_blocks_gate(self):
        package = self.make_package(
            {
                "qa_validation": True,
                "client_acceptance": True,
                "provider_configuration": True,
                "secure_credentials": True,
                "monitoring_logging": False,
            }
        )

        result = self.gate.evaluate(package)

        self.assertFalse(result.ready)
        self.assertIn("PR-006", {check.check_id for check in result.checks if not check.passed})


if __name__ == "__main__":
    unittest.main()
