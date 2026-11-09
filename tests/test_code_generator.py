"""Tests for contract-driven, non-executing capability code generation."""

import json
import tempfile
import unittest
from pathlib import Path

from app.upgrade.capability_specification import (
    CapabilityDesign,
    CapabilitySpecificationBuilder,
    ContractField,
)
from app.upgrade.code_generator import CapabilityCodeGenerator
from app.upgrade.evidence_verifier import CapabilityVerificationResult
from app.upgrade.researcher import CapabilityDiscovery, CapabilityResearchRequest
from app.tools.executor import ToolExecutionResult


class FakeExecutor:
    def __init__(self, content):
        self.content = content
        self.calls = []

    def execute(self, tool_name, **kwargs):
        self.calls.append((tool_name, kwargs))
        return ToolExecutionResult(
            success=True,
            tool_name=tool_name,
            output={"success": True, "content": self.content},
        )


class CapabilityCodeGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.request = CapabilityResearchRequest(
            capability="text_normalization",
            required_functions=["normalize_name"],
        )
        self.discovery = CapabilityDiscovery(
            name="internal_text_normalizer",
            solution_type="internal",
            description="Local text normalization without external access.",
            capabilities=["text_normalization"],
            integration_methods=["Pure Python function"],
            security_considerations=["No network or credential access."],
            requires_external_service=False,
        )
        self.verification = CapabilityVerificationResult(
            solution_name="internal_text_normalizer",
            capability="text_normalization",
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            verified=True,
            source="https://docs.example.com/text-normalization",
        )
        self.design = CapabilityDesign(
            purpose="Normalize a person's display name.",
            solution_name="internal_text_normalizer",
            inputs=[
                ContractField("name", "string", "The display name to normalize.")
            ],
            outputs=[
                ContractField("normalized_name", "string", "The normalized display name.")
            ],
            permissions=["read"],
            acceptance_tests=["Trim surrounding whitespace and title-case the name."],
            rollback_strategy="Remove the generated local capability version.",
            evidence_sources=["https://docs.example.com/text-normalization"],
        )
        self.specification = CapabilitySpecificationBuilder().build(
            self.request,
            self.discovery,
            self.design,
            verification=self.verification,
        )
        self.generated = {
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

    def test_complete_local_contract_generates_validated_source_and_tests(self):
        executor = FakeExecutor(json.dumps(self.generated))
        generator = CapabilityCodeGenerator(executor=executor)

        result = generator.generate(self.specification)

        self.assertTrue(result.success, result.errors)
        self.assertEqual(len(result.source_sha256), 64)
        self.assertIn("def handle(**kwargs)", result.entrypoint_source)
        self.assertIn("def test_handle_normalizes_name", result.test_source)
        self.assertEqual([item[0] for item in executor.calls], ["llm"])

    def test_incomplete_contract_never_calls_generation_model(self):
        executor = FakeExecutor(json.dumps(self.generated))
        generator = CapabilityCodeGenerator(executor=executor)
        self.specification.verification_passed = False

        result = generator.generate(self.specification)

        self.assertFalse(result.success)
        self.assertTrue(result.errors)
        self.assertEqual(executor.calls, [])

    def test_external_account_permissions_are_blocked_until_broker_exists(self):
        executor = FakeExecutor(json.dumps(self.generated))
        generator = CapabilityCodeGenerator(executor=executor)
        self.specification.permissions = ["external_read"]

        result = generator.generate(self.specification)

        self.assertFalse(result.success)
        self.assertIn("host-mediated", result.errors[0])
        self.assertEqual(executor.calls, [])

    def test_unapproved_import_is_rejected_without_execution(self):
        malicious = dict(self.generated)
        malicious["entrypoint_source"] = (
            "import os\n"
            "def normalize_name(value):\n"
            "    return value.strip()\n"
            "def handle(**kwargs):\n"
            "    return normalize_name(kwargs['name'])\n"
        )
        generator = CapabilityCodeGenerator(
            executor=FakeExecutor(json.dumps(malicious))
        )

        result = generator.generate(self.specification)

        self.assertFalse(result.success)
        self.assertTrue(any("unapproved module: os" in item for item in result.errors))

    def test_missing_required_function_is_rejected(self):
        incomplete = dict(self.generated)
        incomplete["entrypoint_source"] = (
            "def handle(**kwargs):\n"
            "    return {'normalized_name': kwargs['name']}\n"
        )
        generator = CapabilityCodeGenerator(
            executor=FakeExecutor(json.dumps(incomplete))
        )

        result = generator.generate(self.specification)

        self.assertFalse(result.success)
        self.assertTrue(any("missing required function: normalize_name" in item for item in result.errors))

    def test_validated_artifact_writes_only_into_empty_staging_directory(self):
        generator = CapabilityCodeGenerator(
            executor=FakeExecutor(json.dumps(self.generated))
        )
        result = generator.generate(self.specification)
        self.assertTrue(result.success, result.errors)

        with tempfile.TemporaryDirectory() as directory:
            output = generator.write_artifact(result, directory)
            self.assertEqual(output, directory)
            self.assertTrue(Path(directory, "auto_engine_entrypoint.py").is_file())
            self.assertTrue(Path(directory, "test_generated_capability.py").is_file())
            with self.assertRaises(ValueError):
                generator.write_artifact(result, directory)


if __name__ == "__main__":
    unittest.main()
