"""Structured execution planning for Auto Engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List


@dataclass
class ToolExecutionStep:
    """One planned execution of a registered tool."""

    tool_name: str
    arguments: Dict[str, Any] = field(default_factory=dict)
    requires_approval: bool = False
    description: str = ""


@dataclass
class ExecutionPlan:
    """Non-executing plan describing the tool actions to perform."""

    steps: List[ToolExecutionStep] = field(default_factory=list)
    missing_tools: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Return a serializable representation of the plan."""
        return asdict(self)
