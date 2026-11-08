"""Regression tests for Auto Engine's controlled tool executor."""

import tempfile
import unittest
from pathlib import Path

from app.upgrade.approval_manager import ApprovalManager
from app.tools.executor import ImplementationApproval, ToolApproval, ToolExecutor
from app.tools.registry import ToolDefinition, ToolRegistry


class ToolExecutorTests(unittest.TestCase):
    """Verify tool execution remains inside the registry and approval boundary."""

    def setUp(self):
        self.registry = ToolRegistry()
        self.executor = ToolExecutor(registry=self.registry)

        self.registry.register(
            ToolDefinition(
                name="test_tool",
                description="Test tool.",
                category="test",
                capabilities=["testing"],
                permissions=["test"],
                enabled=True,
                requires_approval=False,
            )
        )

    def test_registered_tool_executes(self):
        self.executor.register_implementation(
            "test_tool",
            lambda value: value * 2,
        )

        result = self.executor.execute(
            "test_tool",
            value=5,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.output, 10)
        self.assertFalse(result.requires_approval)

    def test_unknown_tool_is_rejected(self):
        result = self.executor.execute("unknown_tool")

        self.assertFalse(result.success)
        self.assertEqual(result.error, "Unknown tool.")

    def test_disabled_tool_is_rejected(self):
        tool = self.registry.get("test_tool")
        tool.enabled = False

        self.executor.register_implementation(
            "test_tool",
            lambda: "should not run",
        )

        result = self.executor.execute("test_tool")

        self.assertFalse(result.success)
        self.assertEqual(result.error, "Tool is disabled.")

    def test_approval_required_before_execution(self):
        tool = self.registry.get("test_tool")
        tool.requires_approval = True

        called = []

        self.executor.register_implementation(
            "test_tool",
            lambda: called.append(True),
        )

        result = self.executor.execute("test_tool")

        self.assertFalse(result.success)
        self.assertTrue(result.requires_approval)
        self.assertFalse(result.approval_granted)
        self.assertEqual(
            result.error,
            "Valid human approval is required before this tool can execute.",
        )
        self.assertEqual(called, [])

    def test_boolean_approval_bypass_is_rejected(self):
        tool = self.registry.get("test_tool")
        tool.requires_approval = True

        called = []

        self.executor.register_implementation(
            "test_tool",
            lambda: called.append(True),
        )

        with self.assertRaises(TypeError):
            self.executor.execute(
                "test_tool",
                approval_granted=True,
            )

        self.assertEqual(called, [])

    def test_wrong_tool_approval_is_rejected(self):
        tool = self.registry.get("test_tool")
        tool.requires_approval = True

        called = []

        self.executor.register_implementation(
            "test_tool",
            lambda: called.append(True),
        )

        approval = ToolApproval(
            tool_name="different_tool",
            status="approved",
            approved_by="client",
        )

        result = self.executor.execute(
            "test_tool",
            approval=approval,
        )

        self.assertFalse(result.success)
        self.assertFalse(result.approval_granted)
        self.assertEqual(called, [])

    def test_unapproved_status_is_rejected(self):
        tool = self.registry.get("test_tool")
        tool.requires_approval = True

        self.executor.register_implementation(
            "test_tool",
            lambda: "should not run",
        )

        approval = ToolApproval(
            tool_name="test_tool",
            status="pending",
            approved_by="client",
        )

        result = self.executor.execute(
            "test_tool",
            approval=approval,
        )

        self.assertFalse(result.success)
        self.assertFalse(result.approval_granted)

    def test_valid_structured_approval_executes(self):
        tool = self.registry.get("test_tool")
        tool.requires_approval = True

        self.executor.register_implementation(
            "test_tool",
            lambda value: value + 1,
        )

        approval = ToolApproval(
            tool_name="test_tool",
            status="approved",
            approved_by="client",
            scope="execute",
            reason="Client approved this tool execution.",
        )

        result = self.executor.execute(
            "test_tool",
            approval=approval,
            value=4,
        )

        self.assertTrue(result.success)
        self.assertEqual(result.output, 5)
        self.assertTrue(result.requires_approval)
        self.assertTrue(result.approval_granted)
        self.assertEqual(
            result.metadata["approval"]["approved_by"],
            "client",
        )

    def test_missing_implementation_is_rejected(self):
        result = self.executor.execute("test_tool")

        self.assertFalse(result.success)
        self.assertEqual(
            result.error,
            "No implementation is registered for this tool.",
        )

    def test_unknown_tool_cannot_receive_implementation(self):
        with self.assertRaises(ValueError):
            self.executor.register_implementation(
                "unknown_tool",
                lambda: "should never register",
            )

    def test_non_callable_implementation_is_rejected(self):
        with self.assertRaises(TypeError):
            self.executor.register_implementation(
                "test_tool",
                "not_callable",
            )


    def test_duplicate_implementation_registration_requires_explicit_replace(self):
        original = lambda: "original"
        replacement = lambda: "replacement"

        self.executor.register_implementation(
            "test_tool",
            original,
        )

        with self.assertRaises(ValueError):
            self.executor.register_implementation(
                "test_tool",
                replacement,
            )

        result = self.executor.execute("test_tool")

        self.assertTrue(result.success)
        self.assertEqual(result.output, "original")

    def test_explicit_replace_updates_implementation(self):
        original = lambda: "original"
        replacement = lambda: "replacement"

        self.executor.register_implementation(
            "test_tool",
            original,
        )

        self.executor.register_implementation(
            "test_tool",
            replacement,
            replace=True,
        )

        result = self.executor.execute("test_tool")

        self.assertTrue(result.success)
        self.assertEqual(result.output, "replacement")


    def test_protected_implementation_replace_requires_authorization(self):
        tool = self.registry.get("test_tool")
        tool.protected = True

        original = lambda: "original"
        replacement = lambda: "replacement"

        self.executor.register_implementation(
            "test_tool",
            original,
        )

        with self.assertRaises(PermissionError):
            self.executor.register_implementation(
                "test_tool",
                replacement,
                replace=True,
            )

        result = self.executor.execute("test_tool")

        self.assertTrue(result.success)
        self.assertEqual(result.output, "original")

    def test_wrong_implementation_authorization_is_rejected(self):
        tool = self.registry.get("test_tool")
        tool.protected = True

        original = lambda: "original"
        replacement = lambda: "replacement"

        self.executor.register_implementation(
            "test_tool",
            original,
        )

        approval = ImplementationApproval(
            tool_name="different_tool",
            status="approved",
            approved_by="admin",
        )

        with self.assertRaises(PermissionError):
            self.executor.register_implementation(
                "test_tool",
                replacement,
                replace=True,
                approval=approval,
            )

        result = self.executor.execute("test_tool")

        self.assertTrue(result.success)
        self.assertEqual(result.output, "original")

    def test_valid_implementation_authorization_allows_protected_replace(self):
        tool = self.registry.get("test_tool")
        tool.protected = True

        original = lambda: "original"
        replacement = lambda: "replacement"

        self.executor.register_implementation(
            "test_tool",
            original,
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            approvals = ApprovalManager(
                Path(temp_dir) / "approvals.json",
                approver_token="test-approver-secret",
                approver_id="admin",
            )
            request = approvals.create_request(
                action="replace_implementation",
                target="test_tool",
                version="1.0.0",
                artifact_digest="c" * 64,
                requested_by="test",
            )
            approvals.decide(
                request.request_id,
                decision="approved",
                decided_by="admin",
                reason="Authorized implementation replacement.",
                approver_token="test-approver-secret",
            )
            executor = ToolExecutor(
                registry=self.registry,
                approval_manager=approvals,
            )
            approval = ImplementationApproval(
                tool_name="test_tool",
                status="approved",
                approved_by="admin",
                scope="register",
                reason="Authorized implementation replacement.",
                approval_request_id=request.request_id,
                version="1.0.0",
                artifact_digest="c" * 64,
            )

            executor.register_implementation(
                "test_tool",
                replacement,
                replace=True,
                approval=approval,
            )

            result = executor.execute("test_tool")
            self.assertTrue(result.success)
            self.assertEqual(result.output, "replacement")

    def test_generated_capability_requires_durable_approval_before_first_registration(self):
        tool = ToolDefinition(
            name="reporting_platform",
            description="Generated capability.",
            category="platform",
            enabled=False,
            requires_approval=True,
            metadata={
                "implementation_status": "not_registered",
                "activation_status": "pending_human_approval",
            },
        )
        self.registry.register(tool)

        with self.assertRaises(PermissionError):
            self.executor.register_implementation(
                "reporting_platform",
                lambda: "unapproved",
            )

        self.assertFalse(self.executor.has_implementation("reporting_platform"))

    def test_fabricated_implementation_approval_is_rejected(self):
        tool = ToolDefinition(
            name="reporting_platform",
            description="Generated capability.",
            category="platform",
            metadata={
                "implementation_status": "not_registered",
                "activation_status": "pending_human_approval",
            },
        )
        self.registry.register(tool)
        approval = ImplementationApproval(
            tool_name="reporting_platform",
            status="approved",
            approved_by="admin",
            scope="register",
            reason="Claimed approval without a ledger record.",
            approval_request_id="not-a-real-request",
            version="1.0.0",
            artifact_digest="d" * 64,
        )

        with self.assertRaises(PermissionError):
            self.executor.register_implementation(
                "reporting_platform",
                lambda: "must not register",
                approval=approval,
            )

        self.assertFalse(self.executor.has_implementation("reporting_platform"))


if __name__ == "__main__":
    unittest.main()
