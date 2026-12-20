"""Regression tests for the automation capability catalog."""

from app.tools.catalog import FOUNDATIONAL_TOOLS


def test_prompt_engineering_is_part_of_the_automation_tool_group():
    prompt_tool = next(
        tool for tool in FOUNDATIONAL_TOOLS
        if tool.name == "prompt_engineering"
    )

    assert prompt_tool.category == "automation"
    assert {
        "prompt_engineering",
        "prompt_design",
        "prompt_optimization",
        "prompt_evaluation",
    }.issubset(set(prompt_tool.capabilities))
