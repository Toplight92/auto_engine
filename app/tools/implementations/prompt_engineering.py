"""Prompt engineering tool implementation."""

from __future__ import annotations

from typing import Any, Dict

from app.agents.prompt_engineer import PromptEngineerAgent
from app.core.models import ClientRequest


def execute_prompt_engineering(**kwargs: Any) -> Dict[str, Any]:
    """Create a structured prompt specification locally."""

    raw_request = kwargs.get("request", kwargs.get("raw_request", ""))
    client_name = kwargs.get("client_name", "")

    if not isinstance(raw_request, str) or not raw_request.strip():
        raise ValueError("A non-empty request is required.")

    if not isinstance(client_name, str):
        raise ValueError("client_name must be a string.")

    role = kwargs.get("role", "AI automation assistant")
    output_format = kwargs.get("output_format", "Clear, structured response")

    if not isinstance(role, str) or not role.strip():
        raise ValueError("role must be a non-empty string.")

    if not isinstance(output_format, str) or not output_format.strip():
        raise ValueError("output_format must be a non-empty string.")

    request = ClientRequest(
        raw_request=raw_request.strip(),
        client_name=client_name.strip(),
    )

    specification = PromptEngineerAgent().create_prompt(
        request=request,
        role=role.strip(),
        output_format=output_format.strip(),
    )

    return {
        "success": True,
        "execution_mode": "local_reference",
        "role": specification.role,
        "context": specification.context,
        "task": specification.task,
        "instructions": specification.instructions,
        "constraints": specification.constraints,
        "output_format": specification.output_format,
        "evaluation_criteria": specification.evaluation_criteria,
        "prompt_text": specification.prompt_text,
        "provider_contacted": False,
    }


def register_prompt_engineering_implementation(executor: Any) -> None:
    """Register the prompt engineering implementation."""

    executor.register_implementation(
        "prompt_engineering",
        execute_prompt_engineering,
    )
