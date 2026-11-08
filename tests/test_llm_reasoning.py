import unittest

from app.core.llm_reasoning import LLMReasoning
from app.tools.executor import ToolExecutionResult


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
