"""Regression tests for Auto Engine's controlled upgrade system."""

import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from app.upgrade.coordinator import UpgradeCoordinator
from app.upgrade.evidence_verifier import (
    CapabilityVerificationEvidence,
    CapabilityEvidenceVerifier,
)
from app.upgrade.researcher import (
    CapabilityResearchRequest,
    CapabilityResearcher,
)
from app.upgrade.security_gate import AutomatedUpgradeGate
from app.upgrade.sandbox_validator import SandboxValidator, SandboxValidationResult
from app.upgrade.upgrade_lab import UpgradeLab
from app.upgrade.version_manager import VersionManager


class UpgradeSystemTests(unittest.TestCase):
    """Verify the controlled capability-upgrade safety boundary."""

    def setUp(self):
        self.versions = VersionManager()
        self.researcher = CapabilityResearcher()
        self.lab = UpgradeLab()
        self.security_gate = AutomatedUpgradeGate()
        self.sandbox = SandboxValidator()

        self.coordinator = UpgradeCoordinator(
            versions=self.versions,
        )

    def test_safe_external_api_upgrade(self):
        """A low-risk external API solution can reach authorization."""

        evidence = CapabilityVerificationEvidence(
            solution_name="payment_gateway_api_provider",
            capability="payment_gateway",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            source="independent_test_verification",
            notes=["Test fixture represents independently verified evidence."],
        )

        plan = self.coordinator.plan_upgrade(
            "payment_gateway",
            proposed_version="0.1.0",
            verification_evidence=evidence,
        )

        self.assertEqual(
            plan.selected_solution,
            "payment_gateway_api_provider",
        )
        self.assertIsNotNone(plan.version)
        self.assertEqual(plan.version.status, "security_verified")
        self.assertTrue(plan.specifications)
        self.assertTrue(
            all(not item.ready_for_generation for item in plan.specifications)
        )
        self.assertTrue(
            any(
                "No structured capability design" in error
                for item in plan.specifications
                for error in item.validation_errors
            )
        )

    def test_restricted_internal_solution_is_quarantined(self):
        """Internal implementations must not pass automatic activation."""

        research = self.researcher.research(
            CapabilityResearchRequest(
                capability="payment_gateway",
            )
        )

        internal = next(
            item
            for item in research.discoveries
            if item.solution_type == "internal"
        )

        evaluation = self.lab.evaluate(internal)
        result = self.security_gate.evaluate(
            internal,
            evaluation,
        )

        self.assertFalse(result.approved)
        self.assertTrue(result.quarantined)
        self.assertTrue(
            any(
                check.name == "execution_policy"
                and not check.passed
                for check in result.checks
            )
        )

    def test_dangerous_capability_is_blocked(self):
        """Capabilities explicitly prohibited by policy cannot auto-approve."""

        research = self.researcher.research(
            CapabilityResearchRequest(
                capability="arbitrary_shell_execution",
            )
        )

        discovery = research.discoveries[0]
        evaluation = self.lab.evaluate(discovery)

        result = self.security_gate.evaluate(
            discovery,
            evaluation,
        )

        self.assertFalse(result.approved)
        self.assertTrue(result.quarantined)
        self.assertTrue(
            any(
                check.name == "capability_policy"
                and not check.passed
                for check in result.checks
            )
        )

    def test_sandbox_blocks_forbidden_execution_pattern(self):
        """Forbidden execution primitives must fail sandbox validation."""

        result = self.sandbox.validate(
            target="malicious_test_artifact",
            source_text="import os\nos.system('whoami')\n",
        )

        self.assertFalse(result.safe)
        self.assertTrue(result.quarantined)
        self.assertTrue(
            any(
                check.name == "forbidden_pattern_scan"
                and not check.passed
                for check in result.checks
            )
        )

    @patch("app.upgrade.sandbox_validator.shutil.which", return_value="/usr/bin/clamscan")
    @patch("app.upgrade.sandbox_validator.subprocess.run")
    def test_sandbox_accepts_safe_source_after_clean_malware_scan(self, mock_run, _mock_which):
        """Safe source passes pre-activation checks only after a clean ClamAV scan."""

        mock_run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
        result = self.sandbox.validate(
            target="safe_test_artifact",
            source_text="def hello():\n    return 'hello'\n",
        )

        self.assertTrue(result.safe)
        self.assertFalse(result.quarantined)
        self.assertEqual(result.decision, "pre_activation_checks_pass")
        self.assertTrue(any(check.name == "malware_scan" and check.passed for check in result.checks))

    @patch("app.upgrade.sandbox_validator.shutil.which", return_value=None)
    def test_sandbox_quarantines_executable_source_when_clamav_missing(self, _mock_which):
        """Executable source must not pass when the malware scanner is unavailable."""

        result = self.sandbox.validate(
            target="unscanned_artifact",
            source_text="def hello():\n    return 'hello'\n",
        )

        self.assertFalse(result.safe)
        self.assertTrue(result.quarantined)
        self.assertTrue(any(check.name == "malware_scan" and not check.passed for check in result.checks))

    @patch("app.upgrade.sandbox_validator.shutil.which", return_value="/usr/bin/clamscan")
    @patch("app.upgrade.sandbox_validator.subprocess.run")
    def test_sandbox_quarantines_clamav_detection(self, mock_run, _mock_which):
        """A ClamAV detection must fail closed."""

        mock_run.return_value = SimpleNamespace(returncode=1, stdout="FOUND", stderr="")
        result = self.sandbox.validate(
            target="detected_artifact",
            source_text="def hello():\n    return 'hello'\n",
        )

        self.assertFalse(result.safe)
        self.assertTrue(result.quarantined)

    @patch("app.upgrade.sandbox_validator.shutil.which", return_value="/usr/bin/clamscan")
    @patch("app.upgrade.sandbox_validator.subprocess.run")
    def test_sandbox_recursively_scans_upgrade_directory(self, mock_run, _mock_which):
        """Upgrade directories receive source inspection and recursive malware scanning."""

        mock_run.return_value = SimpleNamespace(returncode=0, stdout="", stderr="")
        with tempfile.TemporaryDirectory() as artifact_dir:
            Path(artifact_dir, "adapter.py").write_text(
                "def connect():\n    return True\n",
                encoding="utf-8",
            )
            result = self.sandbox.validate(
                target="directory_upgrade",
                artifact_path=artifact_dir,
            )

        self.assertTrue(result.safe)
        scan_command = mock_run.call_args.args[0]
        self.assertIn("--recursive", scan_command)
        self.assertEqual(scan_command[-1], artifact_dir)

    def test_version_manager_tracks_registered_version(self):
        """Version records remain queryable after registration."""

        record = self.versions.register(
            "payment_gateway",
            "0.1.0",
            status="security_verified",
        )

        self.assertEqual(
            self.versions.get_current("payment_gateway"),
            record,
        )
        self.assertTrue(
            self.versions.has_version(
                "payment_gateway",
                "0.1.0",
            )
        )
        self.assertEqual(
            record.status,
            "security_verified",
        )


    def test_authorized_upgrade_registers_controlled_capability(self):
        """Authorized upgrades register safely without attaching implementations."""
        from app.tools.registry import ToolRegistry

        registry = ToolRegistry()
        coordinator = UpgradeCoordinator(registry=registry)

        evidence = CapabilityVerificationEvidence(
            solution_name="figma_official_integration",
            capability="figma_automation",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            source="independent_test_verification",
            notes=["Test fixture represents independently verified evidence."],
        )

        plan = coordinator.plan_upgrade(
            "figma_automation",
            project_context="Capability activation regression test",
            verification_evidence=evidence,
        )

        self.assertEqual(plan.decision, "registered_implementation_pending")
        self.assertEqual(plan.status, "implementation_pending")
        self.assertFalse(plan.ready_for_activation)
        self.assertFalse(plan.automated_tests_passed)
        self.assertEqual(plan.selected_solution, "figma_official_integration")

        tool = registry.get("figma_automation_platform")

        self.assertIsNotNone(tool)
        self.assertFalse(tool.enabled)
        self.assertTrue(tool.requires_approval)
        self.assertEqual(
            tool.metadata.get("implementation_status"),
            "not_registered",
        )
        self.assertEqual(
            tool.metadata.get("activation_status"),
            "pending_human_approval",
        )
        self.assertEqual(
            tool.metadata.get("solution"),
            "figma_official_integration",
        )
        self.assertEqual(
            tool.metadata.get("version"),
            "0.1.0",
        )



    def test_callable_simulation_is_researched_for_production_upgrade(self):
        """A callable simulation must not short-circuit production upgrade research."""

        class ResearchStarted(Exception):
            pass

        class SimulatedCapabilityAudit:
            def audit(self, capabilities):
                return SimpleNamespace(
                    complete=True,
                    production_complete=False,
                    missing_capabilities=[],
                    simulated_capabilities=list(capabilities),
                    production_missing_capabilities=list(capabilities),
                )

        class ResearchProbe:
            def research(self, request):
                raise ResearchStarted(request.capability)

        coordinator = UpgradeCoordinator(
            auditor=SimulatedCapabilityAudit(),
            researcher=ResearchProbe(),
        )

        with self.assertRaises(ResearchStarted) as raised:
            coordinator.plan_upgrade("database")

        self.assertEqual(str(raised.exception), "database")

if __name__ == "__main__":
    unittest.main()


class CapabilityActivatorSecurityBoundaryTests(unittest.TestCase):
    """Verify the activator cannot be used without approved security evidence."""

    def _make_discovery_and_evaluation(self):
        researcher = CapabilityResearcher()
        research = researcher.research(
            CapabilityResearchRequest(
                capability="figma_automation",
            )
        )
        discovery = next(
            item
            for item in research.discoveries
            if item.solution_type == "external_platform"
        )
        lab = UpgradeLab()
        evaluation = lab.evaluate(discovery)
        gate = AutomatedUpgradeGate()
        evidence = CapabilityVerificationEvidence(
            solution_name=discovery.name,
            capability=discovery.capabilities[0],
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            source="independent_test_verification",
            notes=["Test fixture represents independently verified evidence."],
        )

        verifier = CapabilityEvidenceVerifier()
        verification = verifier.verify(
            discovery,
            capability=discovery.capabilities[0],
            evidence=evidence,
        )

        discovery.provenance_verified = verification.provenance_verified
        discovery.security_metadata_verified = (
            verification.security_metadata_verified
        )
        discovery.integration_method_verified = (
            verification.integration_method_verified
        )
        discovery.provider_identity_verified = (
            verification.provider_identity_verified
        )
        discovery.verification_notes = list(verification.notes)

        evaluation = lab.evaluate(discovery)
        security_result = gate.evaluate(discovery, evaluation)
        return discovery, security_result

    def test_direct_activation_without_security_result_is_blocked(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.capability_activator import CapabilityActivator

        activator = CapabilityActivator(registry=ToolRegistry())

        with self.assertRaises(PermissionError):
            activator.activate(
                "figma_automation",
                "figma_official_integration",
            )

    def test_unapproved_security_result_is_blocked(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.capability_activator import CapabilityActivator

        activator = CapabilityActivator(registry=ToolRegistry())
        discovery, security_result = self._make_discovery_and_evaluation()

        security_result.approved = False

        with self.assertRaises(PermissionError):
            activator.activate(
                discovery.capabilities[0],
                discovery.name,
                security_result=security_result,
            )

    def test_mismatched_capability_is_blocked(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.capability_activator import CapabilityActivator

        activator = CapabilityActivator(registry=ToolRegistry())
        _, security_result = self._make_discovery_and_evaluation()

        with self.assertRaises(PermissionError):
            activator.activate(
                "different_capability",
                security_result.solution_name,
                security_result=security_result,
            )

    def test_valid_security_result_allows_registration_only(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.capability_activator import CapabilityActivator

        registry = ToolRegistry()
        activator = CapabilityActivator(registry=registry)
        discovery, security_result = self._make_discovery_and_evaluation()

        result = activator.activate(
            discovery.capabilities[0],
            discovery.name,
            security_result=security_result,
        )

        self.assertTrue(result.registered)
        self.assertFalse(result.enabled)
        self.assertFalse(result.implementation_ready)

        tool = registry.get("figma_automation_platform")
        self.assertIsNotNone(tool)
        self.assertEqual(
            tool.metadata.get("implementation_status"),
            "not_registered",
        )
        self.assertTrue(tool.requires_approval)


if __name__ == "__main__":
    unittest.main()


class UpgradeCoordinatorIsolatedExecutionTests(unittest.TestCase):
    """Verify executable upgrade artifacts use isolated tests before registration."""

    def _verification_evidence(self):
        return CapabilityVerificationEvidence(
            solution_name="figma_official_integration",
            capability="figma_automation",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            source="independent_test_verification",
            notes=["Test fixture represents independently verified evidence."],
        )

    def test_executable_artifact_requires_and_runs_isolated_tests(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.isolated_sandbox import IsolatedSandboxResult
        from app.upgrade.artifact_store import ArtifactStore
        from app.upgrade.approval_manager import ApprovalManager

        class StaticSandbox:
            def __init__(self):
                self.artifact_path = None

            def validate(self, *, target, artifact_path=None):
                self.artifact_path = artifact_path
                return SandboxValidationResult(
                    target=target,
                    safe=True,
                    quarantined=False,
                    decision="pre_activation_checks_pass",
                )

        class RuntimeSandbox:
            def __init__(self):
                self.called = False

            def run_tests(self, artifact_dir, *, image):
                self.called = True
                return IsolatedSandboxResult(
                    artifact_dir=artifact_dir,
                    image=image,
                    available=True,
                    executed=True,
                    passed=True,
                    quarantined=False,
                    exit_code=0,
                    reason="Isolated test suite completed successfully.",
                )

        static_sandbox = StaticSandbox()
        runtime_sandbox = RuntimeSandbox()
        registry = ToolRegistry()

        with tempfile.TemporaryDirectory() as artifact_dir, tempfile.TemporaryDirectory() as store_dir:
            coordinator = UpgradeCoordinator(
                registry=registry,
                sandbox=static_sandbox,
                isolated_sandbox=runtime_sandbox,
                versions=VersionManager(),
                artifact_store=ArtifactStore(Path(store_dir) / "artifacts"),
                approvals=ApprovalManager(
                    Path(store_dir) / "approvals.json",
                    approver_token="test-approver-secret",
                    approver_id="test-operator",
                ),
            )
            plan = coordinator.plan_upgrade(
                "figma_automation",
                artifact_dir=artifact_dir,
                sandbox_image="python:3.12-slim@sha256:" + ("a" * 64),
                verification_evidence=self._verification_evidence(),
            )
            self.assertIsNotNone(plan.artifact_snapshot)
            self.assertIsNone(plan.approval_request)
            self.assertIn(
                "Implementation approval blocked: the matching capability contract is missing or not generation-ready.",
                plan.reasons,
            )
            self.assertEqual(
                plan.artifact_snapshot.digest,
                coordinator.artifact_store.verify_snapshot(
                    "figma_automation",
                    "0.1.0",
                ).digest,
            )

        self.assertTrue(runtime_sandbox.called)
        self.assertEqual(static_sandbox.artifact_path, artifact_dir)
        self.assertTrue(plan.automated_tests_passed)
        self.assertTrue(plan.isolated_validation.passed)
        self.assertFalse(plan.ready_for_activation)
        tool = registry.get("figma_automation_platform")
        self.assertIsNotNone(tool)
        self.assertFalse(tool.enabled)

    def test_complete_contract_allows_digest_bound_approval_without_activation(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.isolated_sandbox import IsolatedSandboxResult
        from app.upgrade.artifact_store import ArtifactStore
        from app.upgrade.approval_manager import ApprovalManager
        from app.upgrade.capability_specification import CapabilityDesign, ContractField

        class StaticSandbox:
            def validate(self, *, target, artifact_path=None):
                return SandboxValidationResult(
                    target=target,
                    safe=True,
                    quarantined=False,
                    decision="pre_activation_checks_pass",
                )

        class RuntimeSandbox:
            def run_tests(self, artifact_dir, *, image):
                return IsolatedSandboxResult(
                    artifact_dir=artifact_dir,
                    image=image,
                    available=True,
                    executed=True,
                    passed=True,
                    quarantined=False,
                    exit_code=0,
                    reason="Isolated test suite completed successfully.",
                )

        evidence = CapabilityVerificationEvidence(
            solution_name="figma_official_integration",
            capability="figma_automation",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            source="independent_test_verification",
            notes=["Test fixture represents independently verified evidence."],
            verified_external_domains=["api.figma.com"],
        )
        design = CapabilityDesign(
            purpose="Read an explicitly authorized Figma file and return a structured summary.",
            solution_name="figma_official_integration",
            inputs=[
                ContractField("file_id", "string", "ID of the Figma file authorized by the user.")
            ],
            outputs=[
                ContractField("file_summary", "object", "Structured summary of the authorized file.")
            ],
            dependencies=["http_client"],
            permissions=["external_read"],
            external_domains=["api.figma.com"],
            allowed_endpoints=["https://api.figma.com/v1/files/{file_key}"],
            credential_refs=["figma_read_token"],
            approval_conditions=["The user must authorize read access to the selected Figma file."],
            acceptance_tests=[
                "Reject access without an authorized account.",
                "Return a structured summary for an authorized file.",
            ],
            rollback_strategy="Disable the integration and revoke its OAuth grant.",
            evidence_sources=["https://developers.figma.com/docs/rest-api/"],
        )

        registry = ToolRegistry()
        with tempfile.TemporaryDirectory() as artifact_dir, tempfile.TemporaryDirectory() as store_dir:
            Path(artifact_dir, "auto_engine_entrypoint.py").write_text(
                "def handle(**kwargs):\\n    return {'file_id': kwargs['file_id']}\\n",
                encoding="utf-8",
            )
            approval_manager = ApprovalManager(
                Path(store_dir) / "approvals.json",
                approver_token="test-approver-secret",
                approver_id="test-operator",
            )
            coordinator = UpgradeCoordinator(
                registry=registry,
                sandbox=StaticSandbox(),
                isolated_sandbox=RuntimeSandbox(),
                versions=VersionManager(),
                artifact_store=ArtifactStore(Path(store_dir) / "artifacts"),
                approvals=approval_manager,
            )
            plan = coordinator.plan_upgrade(
                "figma_automation",
                required_functions=["read_file", "summarize_file"],
                artifact_dir=artifact_dir,
                sandbox_image="python:3.12-slim@sha256:" + ("a" * 64),
                verification_evidence=evidence,
                capability_design=design,
            )

            tool = registry.get("figma_automation_platform")
            self.assertFalse(tool.enabled)
            coordinator.decide_implementation_approval(
                plan.approval_request.request_id,
                decision="approved",
                decided_by="test-operator",
                reason="Reviewed the verified Figma API contract and exact artifact.",
                approver_token="test-approver-secret",
            )
            implementation = coordinator.register_approved_request(
                plan.approval_request.request_id,
                registered_by="test-operator",
                runtime_image="python:3.12-slim@sha256:" + ("a" * 64),
            )
            self.assertIsNotNone(implementation.execution_broker)
            self.assertEqual(implementation.execution_broker.allowed_domains, {"api.figma.com"})
            self.assertEqual(
                len(implementation.execution_broker.allowed_endpoints["api.figma.com"]),
                1,
            )
            self.assertEqual(implementation.execution_broker.credential_refs, {"figma_read_token"})
            self.assertEqual(implementation.execution_broker.permissions, {"external_read"})
            self.assertTrue(tool.enabled)
            self.assertTrue(tool.requires_approval)
            self.assertEqual(tool.metadata.get("implementation_status"), "registered")

        matching = next(
            item for item in plan.specifications
            if item.solution_name == "figma_official_integration"
        )
        self.assertTrue(matching.ready_for_generation, matching.validation_errors)
        self.assertIsNotNone(plan.artifact_snapshot)
        self.assertIsNotNone(plan.approval_request)
        self.assertEqual(
            plan.approval_request.artifact_digest,
            plan.artifact_snapshot.digest,
        )
        self.assertEqual(plan.approval_request.status, "pending")
        tool = registry.get("figma_automation_platform")
        self.assertIsNotNone(tool)
        self.assertEqual(
            tool.metadata.get("approval_request_id"),
            plan.approval_request.request_id,
        )
        self.assertEqual(
            tool.metadata.get("artifact_digest"),
            plan.artifact_snapshot.digest,
        )
        self.assertTrue(tool.enabled)
        self.assertEqual(
            tool.metadata.get("implementation_status"),
            "registered",
        )
        self.assertFalse(plan.ready_for_activation)

    def test_coordinator_generates_stages_tests_and_requests_approval(self):
        import json
        from app.tools.registry import ToolRegistry
        from app.tools.executor import ToolExecutionResult, ToolExecutor
        from app.upgrade.isolated_sandbox import IsolatedSandboxResult
        from app.upgrade.artifact_store import ArtifactStore
        from app.upgrade.approval_manager import ApprovalManager
        from app.upgrade.capability_specification import CapabilityDesign, ContractField
        from app.upgrade.code_generator import CapabilityCodeGenerator
        from app.upgrade.researcher import CapabilityDiscovery, CapabilityResearchResult
        from app.upgrade.security_gate import SecurityGateResult, SecurityCheck
        from app.upgrade.upgrade_lab import UpgradeEvaluation

        class StaticResearcher:
            def research(self, request):
                discovery = CapabilityDiscovery(
                    name="internal_text_normalizer",
                    solution_type="internal",
                    description="Local text normalization with no external access.",
                    capabilities=[request.capability],
                    integration_methods=["Pure Python function"],
                    security_considerations=["No network or credential access."],
                    requires_external_service=False,
                )
                return CapabilityResearchResult(
                    capability=request.capability,
                    discoveries=[discovery],
                    complete=True,
                )

        class StaticLab:
            def evaluate(self, discovery):
                return UpgradeEvaluation(
                    capability=discovery.capabilities[0],
                    solution_name=discovery.name,
                    compatible=True,
                    security_acceptable=True,
                    testable=True,
                    risk_level="low",
                    recommended_action="approve",
                )

        class StaticSecurityGate:
            def evaluate(self, discovery, evaluation):
                return SecurityGateResult(
                    solution_name=discovery.name,
                    capability=discovery.capabilities[0],
                    risk_level="low",
                    checks=[
                        SecurityCheck(
                            name="test_policy",
                            passed=True,
                            reason="Test policy passed.",
                        )
                    ],
                    approved=True,
                    quarantined=False,
                    decision="auto_approve",
                )

        class StaticSandbox:
            def validate(self, *, target, artifact_path=None):
                return SandboxValidationResult(
                    target=target,
                    safe=True,
                    quarantined=False,
                    decision="pre_activation_checks_pass",
                )

        class RuntimeSandbox:
            def run_tests(self, artifact_dir, *, image):
                return IsolatedSandboxResult(
                    artifact_dir=artifact_dir,
                    image=image,
                    available=True,
                    executed=True,
                    passed=True,
                    quarantined=False,
                    exit_code=0,
                    reason="Generated artifact tests passed in isolation.",
                )

        generated = {
            "entrypoint_source": (
                "def normalize_name(value):\n"
                "    return value.strip().title()\n\n"
                "def handle(**kwargs):\n"
                "    return {'normalized_name': normalize_name(kwargs['name'])}\n"
            ),
            "test_source": (
                "from auto_engine_entrypoint import handle\n\n"
                "def test_handle_normalizes_name():\n"
                "    assert handle(name='ada') == {'normalized_name': 'Ada'}\n"
            ),
        }

        class FakeExecutor:
            def execute(self, tool_name, **kwargs):
                return ToolExecutionResult(
                    success=True,
                    tool_name=tool_name,
                    output={"success": True, "content": json.dumps(generated)},
                )

        evidence = CapabilityVerificationEvidence(
            solution_name="internal_text_normalizer",
            capability="text_normalization",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            source="https://docs.example.com/text-normalization",
        )
        design = CapabilityDesign(
            purpose="Normalize a person's display name.",
            solution_name="internal_text_normalizer",
            inputs=[
                ContractField("name", "string", "The display name to normalize.")
            ],
            outputs=[
                ContractField("normalized_name", "string", "The normalized display name.")
            ],
            permissions=["read"],
            acceptance_tests=["Trim whitespace and title-case the name."],
            rollback_strategy="Remove the generated local capability version.",
            evidence_sources=["https://docs.example.com/text-normalization"],
        )

        registry = ToolRegistry()
        with tempfile.TemporaryDirectory() as generated_dir, tempfile.TemporaryDirectory() as store_dir:
            approval_manager = ApprovalManager(
                Path(store_dir) / "approvals.json",
                approver_token="test-approver-secret",
                approver_id="test-operator",
            )
            executor = ToolExecutor(registry=registry, approval_manager=approval_manager)
            coordinator = UpgradeCoordinator(
                registry=registry,
                researcher=StaticResearcher(),
                lab=StaticLab(),
                security_gate=StaticSecurityGate(),
                sandbox=StaticSandbox(),
                isolated_sandbox=RuntimeSandbox(),
                versions=VersionManager(),
                artifact_store=ArtifactStore(Path(store_dir) / "artifacts"),
                approvals=approval_manager,
                executor=executor,
                code_generator=CapabilityCodeGenerator(executor=FakeExecutor()),
            )
            plan = coordinator.plan_upgrade(
                "text_normalization",
                required_functions=["normalize_name"],
                capability_design=design,
                verification_evidence=evidence,
                generate_implementation=True,
                generated_artifact_dir=generated_dir,
                sandbox_image="python:3.12-slim@sha256:" + ("a" * 64),
            )
            with self.assertRaises(PermissionError):
                coordinator.register_approved_implementation(
                    "text_normalization", version="0.1.0",
                    runtime_image="python:3.12-slim@sha256:" + ("a" * 64),
                    registered_by="test-operator",
                )
            decision = coordinator.decide_implementation_approval(
                plan.approval_request.request_id,
                decision="approved", decided_by="test-operator",
                reason="Reviewed the generated artifact and test result.",
                approver_token="test-approver-secret",
            )
            self.assertEqual(decision.status, "approved")
            coordinator.register_approved_implementation(
                "text_normalization", version="0.1.0",
                runtime_image="python:3.12-slim@sha256:" + ("a" * 64),
                registered_by="test-operator",
            )
            generated_entrypoint_exists = Path(
                generated_dir,
                "auto_engine_entrypoint.py",
            ).is_file()
            generated_tests_exist = Path(
                generated_dir,
                "test_generated_capability.py",
            ).is_file()

        self.assertTrue(plan.generation_result.success, plan.generation_result.errors)
        self.assertTrue(plan.automated_tests_passed)
        self.assertIsNotNone(plan.artifact_snapshot)
        self.assertIsNotNone(plan.approval_request)
        self.assertEqual(
            plan.approval_request.artifact_digest,
            plan.artifact_snapshot.digest,
        )
        self.assertTrue(generated_entrypoint_exists)
        self.assertTrue(generated_tests_exist)
        tool = registry.get("text_normalization_platform")
        self.assertIsNotNone(tool)
        self.assertTrue(executor.has_implementation("text_normalization_platform"))
        self.assertTrue(tool.enabled)
        self.assertTrue(tool.requires_approval)
        self.assertEqual(
            tool.metadata.get("implementation_status"),
            "registered",
        )

    def test_failed_isolated_tests_quarantine_upgrade(self):
        from app.tools.registry import ToolRegistry
        from app.upgrade.isolated_sandbox import IsolatedSandboxResult

        class StaticSandbox:
            def validate(self, *, target, artifact_path=None):
                return SandboxValidationResult(
                    target=target,
                    safe=True,
                    quarantined=False,
                    decision="pre_activation_checks_pass",
                )

        class RuntimeSandbox:
            def run_tests(self, artifact_dir, *, image):
                return IsolatedSandboxResult(
                    artifact_dir=artifact_dir,
                    image=image,
                    available=True,
                    executed=True,
                    passed=False,
                    quarantined=True,
                    exit_code=1,
                    reason="Isolated test suite failed; artifact remains quarantined.",
                )

        registry = ToolRegistry()
        coordinator = UpgradeCoordinator(
            registry=registry,
            sandbox=StaticSandbox(),
            isolated_sandbox=RuntimeSandbox(),
            versions=VersionManager(),
        )

        with tempfile.TemporaryDirectory() as artifact_dir:
            plan = coordinator.plan_upgrade(
                "figma_automation",
                artifact_dir=artifact_dir,
                sandbox_image="python:3.12-slim@sha256:" + ("a" * 64),
                verification_evidence=self._verification_evidence(),
            )

        self.assertTrue(plan.quarantined)
        self.assertFalse(plan.automated_tests_passed)
        self.assertEqual(plan.decision, "quarantine")
        self.assertIsNone(registry.get("figma_automation_platform"))

    def test_artifact_without_pinned_sandbox_image_is_quarantined(self):
        from app.tools.registry import ToolRegistry

        class StaticSandbox:
            def validate(self, *, target, artifact_path=None):
                return SandboxValidationResult(
                    target=target,
                    safe=True,
                    quarantined=False,
                    decision="pre_activation_checks_pass",
                )

        registry = ToolRegistry()
        coordinator = UpgradeCoordinator(
            registry=registry,
            sandbox=StaticSandbox(),
            versions=VersionManager(),
        )

        with tempfile.TemporaryDirectory() as artifact_dir:
            plan = coordinator.plan_upgrade(
                "figma_automation",
                artifact_dir=artifact_dir,
                verification_evidence=self._verification_evidence(),
            )

        self.assertTrue(plan.quarantined)
        self.assertFalse(plan.ready_for_activation)
        self.assertIsNone(registry.get("figma_automation_platform"))

