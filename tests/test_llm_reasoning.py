import json
import unittest

from app.core.llm_reasoning import LLMReasoning
from app.tools.executor import ToolExecutionResult
from app.upgrade.researcher import CapabilityDiscovery, CapabilityResearchRequest
from app.upgrade.research_provider import CapabilityResearchEvidence, RetrievedResearchSource
from app.upgrade.evidence_verifier import CapabilityVerificationResult


class FakeExecutor:
    def __init__(self, result):
        self.result = result
        self.calls = []

    def execute(self, tool_name, **kwargs):
        self.calls.append((tool_name, kwargs))
        return self.result


class LLMReasoningTests(unittest.TestCase):
    def test_structured_json_is_parsed(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=True,
                tool_name="llm",
                output={
                    "success": True,
                    "content": (
                        '{"reasoning_summary":"Use a staged workflow.",'
                        '"recommended_actions":["Validate inputs"],'
                        '"required_capabilities":["workflow_engine"],'
                        '"risks":["External dependency"],'
                        '"missing_information":["Credentials"]}'
                    ),
                },
            )
        )

        reasoning = LLMReasoning(executor=executor)

        result = reasoning.analyze(
            request="Build an automation workflow.",
            architecture={"type": "automation"},
            workflow={"steps": ["validate"]},
            integration_plan={"providers": []},
        )

        self.assertTrue(result.success)
        self.assertEqual(result.reasoning_summary, "Use a staged workflow.")
        self.assertEqual(result.recommended_actions, ["Validate inputs"])
        self.assertEqual(result.required_capabilities, ["workflow_engine"])
        self.assertEqual(result.risks, ["External dependency"])
        self.assertEqual(result.missing_information, ["Credentials"])

        self.assertEqual(len(executor.calls), 1)
        self.assertEqual(executor.calls[0][0], "llm")

    def test_objective_decomposition_parses_permission_scopes(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=True,
                tool_name="llm",
                output={
                    "success": True,
                    "content": (
                        '{"platform":"notion","intent":"workspace_automation",'
                        '"capabilities":[{"name":"notion_page_analysis",'
                        '"purpose":"Read and analyze workspace pages.",'
                        '"permission":"external_read"},'
                        '{"name":"notion_page_creation",'
                        '"purpose":"Create approved workspace pages.",'
                        '"permission":"external_write"}],'
                        '"missing_context":[]}'
                    ),
                },
            )
        )

        result = LLMReasoning(executor=executor).analyze_objective(
            "Create a project tracking workspace in Notion."
        )

        self.assertTrue(result.success)
        self.assertEqual(result.platform, "notion")
        self.assertEqual(
            [item.permission for item in result.capabilities],
            ["external_read", "external_write"],
        )
        self.assertEqual(len(executor.calls), 1)

    def test_capability_design_is_built_from_verified_research(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=True,
                tool_name="llm",
                output={
                    "success": True,
                    "content": (
                        '{"purpose":"Analyze an authorized profile.",'
                        '"inputs":[{"name":"profile_id","data_type":"string",'
                        '"description":"Profile identifier.","required":true}],'
                        '"outputs":[{"name":"summary","data_type":"object",'
                        '"description":"Profile analysis result."}],'
                        '"dependencies":[],"permissions":["external_read"],'
                        '"external_domains":["api.linkedin.com"],'
                        '"allowed_endpoints":["https://api.linkedin.com/v2/me"],'
                        '"credential_refs":["linkedin_read_token"],'
                        '"approval_conditions":["User authorizes account read access."],'
                        '"acceptance_tests":["Reject unauthorized profile reads."],'
                        '"rollback_strategy":"Disable integration and revoke access.",'
                        '"constraints":[]}'
                    ),
                },
            )
        )
        reasoning = LLMReasoning(executor=executor)
        request = CapabilityResearchRequest(
            capability="linkedin_profile_analysis",
            required_functions=["read_profile"],
            research_evidence=CapabilityResearchEvidence(
                sources=[
                    RetrievedResearchSource(
                        url="https://learn.microsoft.com/linkedin/",
                        final_url="https://learn.microsoft.com/linkedin/",
                        title="LinkedIn API docs",
                        content="OAuth scopes are documented here.",
                        content_sha256="b" * 64,
                        official=True,
                        host="learn.microsoft.com",
                    )
                ],
                verified_external_domains=["api.linkedin.com"],
            ),
        )
        discovery = CapabilityDiscovery(
            name="linkedin_official_integration",
            solution_type="external_platform",
            description="LinkedIn integration candidate.",
            capabilities=["linkedin_profile_analysis"],
            integration_methods=["Official API"],
            requires_external_service=True,
        )
        verification = CapabilityVerificationResult(
            solution_name=discovery.name,
            capability=request.capability,
            provenance_verified=True,
            security_metadata_verified=True,
            integration_method_verified=True,
            provider_identity_verified=True,
            verified=True,
            source="https://learn.microsoft.com/linkedin/",
            notes=["Verified independently."],
            verified_external_domains=["api.linkedin.com"],
        )

        design = reasoning.design_capability(request, discovery, verification)

        self.assertIsNotNone(design)
        self.assertEqual(design.solution_name, discovery.name)
        self.assertEqual(design.permissions, ["external_read"])
        self.assertEqual(design.allowed_endpoints, ["https://api.linkedin.com/v2/me"])
        self.assertEqual(design.credential_refs, ["linkedin_read_token"])
        self.assertEqual(design.evidence_sources, [verification.source])
        self.assertEqual(len(design.inputs), 1)
        payload = json.loads(executor.calls[0][1]["messages"][1]["content"])
        self.assertEqual(
            payload["retrieved_documentation"][0]["content"],
            "OAuth scopes are documented here.",
        )
        self.assertEqual(
            payload["retrieved_documentation"][0]["sha256"],
            "b" * 64,
        )
        self.assertEqual([call[0] for call in executor.calls], ["llm"])

    def test_capability_design_refuses_unverified_research(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=True,
                tool_name="llm",
                output={"success": True, "content": "{}"},
            )
        )
        reasoning = LLMReasoning(executor=executor)
        request = CapabilityResearchRequest(capability="new_capability")
        discovery = CapabilityDiscovery(
            name="candidate",
            solution_type="internal",
            description="Candidate.",
            capabilities=["new_capability"],
        )
        verification = CapabilityVerificationResult(
            solution_name="candidate",
            capability="new_capability",
            provenance_verified=False,
            security_metadata_verified=False,
            integration_method_verified=False,
            provider_identity_verified=False,
            verified=False,
            source="",
        )

        self.assertIsNone(
            reasoning.design_capability(request, discovery, verification)
        )
        self.assertEqual(executor.calls, [])

    def test_invalid_json_is_rejected(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=True,
                tool_name="llm",
                output={
                    "success": True,
                    "content": "not valid json",
                },
            )
        )

        result = LLMReasoning(executor=executor).analyze(
            request="Test request.",
            architecture={},
            workflow={},
            integration_plan={},
        )

        self.assertFalse(result.success)
        self.assertEqual(
            result.error,
            "LLM reasoning was not valid JSON.",
        )

    def test_llm_failure_is_reported(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=False,
                tool_name="llm",
                error="Local LLM unavailable.",
            )
        )

        result = LLMReasoning(executor=executor).analyze(
            request="Test request.",
            architecture={},
            workflow={},
            integration_plan={},
        )

        self.assertFalse(result.success)
        self.assertEqual(result.error, "Local LLM unavailable.")

    def test_reasoning_uses_only_llm_tool(self):
        executor = FakeExecutor(
            ToolExecutionResult(
                success=True,
                tool_name="llm",
                output={
                    "success": True,
                    "content": (
                        '{"reasoning_summary":"OK",'
                        '"recommended_actions":[],'
                        '"required_capabilities":[],'
                        '"risks":[],'
                        '"missing_information":[]}'
                    ),
                },
            )
        )

        LLMReasoning(executor=executor).analyze(
            request="Test request.",
            architecture={},
            workflow={},
            integration_plan={},
        )

        self.assertEqual(
            [call[0] for call in executor.calls],
            ["llm"],
        )


if __name__ == "__main__":
    unittest.main()
