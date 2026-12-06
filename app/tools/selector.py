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
    simulated_tools: List[str] = field(default_factory=list)
    production_missing_capabilities: List[str] = field(default_factory=list)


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
        *,
        require_production_ready: bool = False,
    ) -> ToolSelectionResult:
        """Select tools capable of satisfying the requested capabilities."""

        selected_tools: List[ToolDefinition] = []
        missing_capabilities: List[str] = []
        approval_required_tools: List[str] = []
        simulated_tools: List[str] = []
        production_missing_capabilities: List[str] = []

        selected_names = set()

        for capability in required_capabilities:
            if capability.strip().lower() in INTERNAL_CAPABILITIES:
                continue

            callable_matches = [
                tool
                for tool in self.registry.find_by_capability(capability)
                if tool.enabled and self.executor.has_implementation(tool.name)
            ]
            matches = [
                tool for tool in callable_matches
                if str(tool.metadata.get("production_ready", "")).lower()
                in {"true", "yes", "1"}
            ] if require_production_ready else callable_matches

            if not matches:
                missing_capabilities.append(capability)
                if callable_matches:
                    production_missing_capabilities.append(capability)
                    for candidate in callable_matches:
                        if (
                            str(candidate.metadata.get("execution_status", "")).lower()
                            in {"simulated", "reference", "local_simulation"}
                            and candidate.name not in simulated_tools
                        ):
                            simulated_tools.append(candidate.name)
                continue

            tool = matches[0]
            if (
                str(tool.metadata.get("execution_status", "")).lower()
                in {"simulated", "reference", "local_simulation"}
                and tool.name not in simulated_tools
            ):
                simulated_tools.append(tool.name)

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
            simulated_tools=simulated_tools,
            production_missing_capabilities=production_missing_capabilities,
        )


tool_selector = ToolSelector()
