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
from app.upgrade.research_provider import CapabilityResearchEvidence, RetrievedResearchSource
from hashlib import sha256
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

    def test_external_permissions_require_host_broker_usage(self):
        external_source = {
            "entrypoint_source": (
                "def normalize_name(value, host_request):\n"
                "    return host_request('http_request', method='GET', "
                "url='https://api.example.com/v1/names/' + value, "
                "credential_ref='example_token')\n\n"
                "def handle(**kwargs):\n"
                "    return normalize_name(kwargs['name'], kwargs['host_request'])\n"
            ),
            "test_source": (
                "from auto_engine_entrypoint import handle\n\n"
                "def test_handle_uses_host_request():\n"
                "    def fake_host_request(action, **params):\n"
                "        assert action == 'http_request'\n"
                "        return {'status_code': 200}\n"
                "    assert handle(name='ada', host_request=fake_host_request) == {'status_code': 200}\n"
            ),
        }
        self.specification.permissions = ["external_read"]
        self.specification.external_domains = ["api.example.com"]
        self.specification.allowed_endpoints = ["https://api.example.com/v1/names/{name}"]
        self.specification.credential_refs = ["example_token"]
        self.specification.approval_conditions = [
            "The user must authorize external profile reads."
        ]
        executor = FakeExecutor(json.dumps(external_source))
        generator = CapabilityCodeGenerator(executor=executor)

        result = generator.generate(self.specification)

        self.assertTrue(result.success, result.errors)
        self.assertIn("host_request", result.entrypoint_source)
        prompt = executor.calls[0][1]["messages"][0]["content"]
        self.assertIn("host_request", prompt)
        self.assertIn("credential_refs", executor.calls[0][1]["messages"][1]["content"])

    def test_only_hash_verified_official_research_reaches_code_generation(self):
        content = "Official API documentation for the verified provider."
        trusted_source = RetrievedResearchSource(
            url="https://docs.example.com/api",
            final_url="https://docs.example.com/api",
            title="Official API",
            content=content,
            content_sha256=sha256(content.encode("utf-8")).hexdigest(),
            official=True,
            host="docs.example.com",
        )
        tampered_source = RetrievedResearchSource(
            url="https://docs.example.com/tampered",
            final_url="https://docs.example.com/tampered",
            title="Tampered API",
            content="Altered after retrieval.",
            content_sha256="0" * 64,
            official=True,
            host="docs.example.com",
        )
        untrusted_source = RetrievedResearchSource(
            url="https://attacker.example/api",
            final_url="https://attacker.example/api",
            title="Untrusted API",
            content=content,
            content_sha256=sha256(content.encode("utf-8")).hexdigest(),
            official=True,
            host="attacker.example",
        )
        evidence = CapabilityResearchEvidence(
            sources=[trusted_source, tampered_source, untrusted_source],
            verified_external_domains=["docs.example.com"],
        )

        payload = CapabilityCodeGenerator._evidence_payload(
            self.specification,
            evidence,
        )

        self.assertEqual(len(payload), 1)
        self.assertEqual(payload[0]["url"], "https://docs.example.com/api")
        self.assertEqual(payload[0]["content"], content)

    def test_malformed_research_source_url_is_ignored_safely(self):
        source = RetrievedResearchSource(
            url="https://docs.example.com/api",
            final_url="https://[invalid",
            title="Malformed",
            content="Documentation",
            content_sha256=sha256(b"Documentation").hexdigest(),
            official=True,
            host="docs.example.com",
        )
        evidence = CapabilityResearchEvidence(
            sources=[source],
            verified_external_domains=["docs.example.com"],
        )
        self.assertEqual(
            CapabilityCodeGenerator._evidence_payload(self.specification, evidence),
            [],
        )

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
