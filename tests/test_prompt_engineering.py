import pytest

from app.tools.implementations.prompt_engineering import execute_prompt_engineering


def test_prompt_engineering_creates_prompt():
    result = execute_prompt_engineering(
        request="Create an automated customer support workflow.",
        client_name="Test Client",
    )

    assert result["success"] is True
    assert result["task"] == "Create an automated customer support workflow."
    assert result["role"] == "AI automation assistant"
    assert result["prompt_text"]
    assert result["provider_contacted"] is False


def test_prompt_engineering_custom_role_and_format():
    result = execute_prompt_engineering(
        request="Analyze customer feedback.",
        client_name="Acme",
        role="Customer insights analyst",
        output_format="JSON summary",
    )

    assert result["role"] == "Customer insights analyst"
    assert result["output_format"] == "JSON summary"
    assert "Analyze customer feedback." in result["prompt_text"]


def test_prompt_engineering_includes_safety_constraints():
    result = execute_prompt_engineering(
        request="Build a workflow.",
    )

    assert result["constraints"]
    assert any("credentials" in item.lower() for item in result["constraints"])


def test_prompt_engineering_missing_request():
    with pytest.raises(ValueError):
        execute_prompt_engineering(request="")


def test_prompt_engineering_invalid_role():
    with pytest.raises(ValueError):
        execute_prompt_engineering(
            request="Build a workflow.",
            role="",
        )


def test_prompt_engineering_invalid_output_format():
    with pytest.raises(ValueError):
        execute_prompt_engineering(
            request="Build a workflow.",
            output_format="",
        )
