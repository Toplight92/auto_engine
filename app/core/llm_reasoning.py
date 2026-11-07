"""Controlled local-LLM reasoning for Auto Engine."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from app.tools.executor import ToolExecutor


@dataclass
class LLMReasoningResult:
    """Structured engineering reasoning returned by the local LLM."""

    success: bool
    reasoning_summary: str = ""
    recommended_actions: List[str] = field(default_factory=list)
    required_capabilities: List[str] = field(default_factory=list)
    risks: List[str] = field(default_factory=list)
    missing_information: List[str] = field(default_factory=list)
    error: Optional[str] = None


class LLMReasoning:
    """Ask the local LLM for engineering analysis without granting authority."""

    def __init__(
        self,
        executor: Optional[ToolExecutor] = None,
    ) -> None:
        if executor is not None:
            self.executor = executor
        else:
            self.executor = ToolExecutor()
            from app.tools.implementations import register_all_implementations
            register_all_implementations(self.executor)

    def analyze(
        self,
        *,
        request: str,
        architecture: Any,
        workflow: Any,
        integration_plan: Any,
    ) -> LLMReasoningResult:
        """Generate a structured engineering proposal."""

        system_message = (
            "You are the engineering reasoning component of Auto Engine. "
            "Analyze the supplied automation design and return JSON only. "
            "You are advisory only. Do not authorize tools, approvals, "
            "deployment, credentials, or production actions. "
            "Do not claim that external actions were performed. "
            "Return exactly these keys: reasoning_summary, "
            "recommended_actions, required_capabilities, risks, "
            "missing_information. Each list value must be a JSON array "
            "of strings."
        )

        user_payload = {
            "request": request,
            "architecture": self._safe_value(architecture),
            "workflow": self._safe_value(workflow),
            "integration_plan": self._safe_value(integration_plan),
        }

        execution = self.executor.execute(
            "llm",
            messages=[
                {"role": "system", "content": system_message},
                {
                    "role": "user",
                    "content": json.dumps(user_payload, default=str),
                },
            ],
            max_tokens=512,
            temperature=0.2,
            enable_thinking=False,
        )

        if not execution.success:
            return LLMReasoningResult(
                success=False,
                error=execution.error or "LLM reasoning failed.",
            )

        output = execution.output

        if not isinstance(output, dict) or not output.get("success"):
            return LLMReasoningResult(
                success=False,
                error="LLM implementation returned an unsuccessful result.",
            )

        content = output.get("content", "")

        if not isinstance(content, str) or not content.strip():
            return LLMReasoningResult(
                success=False,
                error="LLM returned empty reasoning content.",
            )

        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return LLMReasoningResult(
                success=False,
                error="LLM reasoning was not valid JSON.",
            )

        if not isinstance(parsed, dict):
            return LLMReasoningResult(
                success=False,
                error="LLM reasoning JSON must be an object.",
            )

        return LLMReasoningResult(
            success=True,
            reasoning_summary=self._string_value(
                parsed.get("reasoning_summary")
            ),
            recommended_actions=self._string_list(
                parsed.get("recommended_actions")
            ),
            required_capabilities=self._string_list(
                parsed.get("required_capabilities")
            ),
            risks=self._string_list(parsed.get("risks")),
            missing_information=self._string_list(
                parsed.get("missing_information")
            ),
        )

    @staticmethod
    def _safe_value(value: Any) -> Any:
        """Convert arbitrary agent output into JSON-safe data."""

        if hasattr(value, "__dict__"):
            return {
                key: LLMReasoning._safe_value(item)
                for key, item in vars(value).items()
            }

        if isinstance(value, dict):
            return {
                str(key): LLMReasoning._safe_value(item)
                for key, item in value.items()
            }

        if isinstance(value, (list, tuple)):
            return [LLMReasoning._safe_value(item) for item in value]

        return value

    @staticmethod
    def _string_value(value: Any) -> str:
        return value.strip() if isinstance(value, str) else ""

    @staticmethod
    def _string_list(value: Any) -> List[str]:
        if not isinstance(value, list):
            return []

        return [
            item.strip()
            for item in value
            if isinstance(item, str) and item.strip()
        ]
