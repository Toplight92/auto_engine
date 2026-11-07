"""Tool selection layer for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.tools.registry import ToolDefinition, ToolRegistry, tool_registry
from app.tools.executor import ToolExecutor, tool_executor
from app.upgrade.capability_audit import INTERNAL_CAPABILITIES


@dataclass
class ToolSelectionResult:
    """Structured result from selecting tools for required capabilities."""

    required_capabilities: List[str] = field(default_factory=list)
    selected_tools: List[ToolDefinition] = field(default_factory=list)
    missing_capabilities: List[str] = field(default_factory=list)
    approval_required_tools: List[str] = field(default_factory=list)


class ToolSelector:
    """Select only enabled tools with registered callable implementations."""

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        executor: Optional[ToolExecutor] = None,
    ) -> None:
        self.registry = registry or tool_registry
        self.executor = executor or tool_executor

    def select(
        self,
        required_capabilities: List[str],
    ) -> ToolSelectionResult:
        """Select tools capable of satisfying the requested capabilities."""

        selected_tools: List[ToolDefinition] = []
        missing_capabilities: List[str] = []
        approval_required_tools: List[str] = []

        selected_names = set()

        for capability in required_capabilities:
            if capability.strip().lower() in INTERNAL_CAPABILITIES:
                continue

            matches = [
                tool
                for tool in self.registry.find_by_capability(capability)
                if tool.enabled and self.executor.has_implementation(tool.name)
            ]

            if not matches:
                missing_capabilities.append(capability)
                continue

            tool = matches[0]

            if tool.name not in selected_names:
                selected_tools.append(tool)
                selected_names.add(tool.name)

            if tool.requires_approval and tool.name not in approval_required_tools:
                approval_required_tools.append(tool.name)

        return ToolSelectionResult(
            required_capabilities=list(required_capabilities),
            selected_tools=selected_tools,
            missing_capabilities=missing_capabilities,
            approval_required_tools=approval_required_tools,
        )


tool_selector = ToolSelector()
