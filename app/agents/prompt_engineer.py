"""Prompt engineering agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class PromptSpecification:
    """Structured specification for an AI prompt."""

    role: str
    context: str
    task: str
    instructions: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    output_format: str = "Clear, structured response"
    evaluation_criteria: List[str] = field(default_factory=list)
    prompt_text: str = ""


class PromptEngineerAgent:
    """Create structured, reusable prompts for automation projects."""

    name = "prompt_engineer"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def create_prompt(
        self,
        request: ClientRequest,
        role: str = "AI automation assistant",
        output_format: str = "Clear, structured response",
    ) -> PromptSpecification:
        """Create a foundational prompt specification."""

        task = request.raw_request.strip()

        context = (
            f"Client: {request.client_name or 'Unknown client'}. "
            "The prompt is being developed as part of an automation project."
        )

        instructions = [
            "Understand the provided task before responding.",
            "Use only relevant information from the provided context.",
            "Follow the requested output format.",
            "If required information is missing, identify it clearly.",
            "Do not invent facts, credentials, or unavailable information.",
        ]

        constraints = [
            "Keep the response relevant to the requested task.",
            "State uncertainty when the available information is insufficient.",
            "Protect sensitive information and credentials.",
        ]

        evaluation_criteria = [
            "Task alignment",
            "Accuracy",
            "Completeness",
            "Clarity",
            "Output-format compliance",
            "Safe handling of uncertainty",
        ]

        prompt_text = self._build_prompt(
            role=role,
            context=context,
            task=task,
            instructions=instructions,
            constraints=constraints,
            output_format=output_format,
        )

        specification = PromptSpecification(
            role=role,
            context=context,
            task=task,
            instructions=instructions,
            constraints=constraints,
            output_format=output_format,
            evaluation_criteria=evaluation_criteria,
            prompt_text=prompt_text,
        )

        self.state.set_agent(self.name)
        self.state.set_action("prompt_creation")

        return specification

    @staticmethod
    def _build_prompt(
        role: str,
        context: str,
        task: str,
        instructions: List[str],
        constraints: List[str],
        output_format: str,
    ) -> str:
        """Assemble a reusable structured prompt."""

        instruction_text = "\n".join(
            f"{index}. {item}"
            for index, item in enumerate(instructions, start=1)
        )

        constraint_text = "\n".join(
            f"- {item}"
            for item in constraints
        )

        return (
            f"ROLE:\n{role}\n\n"
            f"CONTEXT:\n{context}\n\n"
            f"TASK:\n{task}\n\n"
            f"INSTRUCTIONS:\n{instruction_text}\n\n"
            f"CONSTRAINTS:\n{constraint_text}\n\n"
            f"OUTPUT FORMAT:\n{output_format}"
        )


prompt_engineer_agent = PromptEngineerAgent()
