"""Capability discovery and availability audit for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional

from app.tools.registry import ToolDefinition, ToolRegistry, tool_registry
from app.tools.executor import ToolExecutor, tool_executor


# Explicitly registered Auto Engine capabilities that are implemented
# internally by specialist agents rather than through executable tools.
INTERNAL_CAPABILITIES = {
    "ui_ux_design",
    "digital_marketing",
    "interior_design",
}


@dataclass
class CapabilityMatch:
    """Result of matching one required capability to available tools."""

    capability: str
    available: bool
    matching_tools: List[str] = field(default_factory=list)


@dataclass
class CapabilityAuditResult:
    """Structured capability availability audit."""

    required_capabilities: List[str] = field(default_factory=list)
    matches: List[CapabilityMatch] = field(default_factory=list)
    available_capabilities: List[str] = field(default_factory=list)
    missing_capabilities: List[str] = field(default_factory=list)
    recommended_tools: List[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """Return True when every required capability is available."""

        return not self.missing_capabilities


class CapabilityAuditor:
    """Determine whether required capabilities have executable tools."""

    name = "capability_auditor"

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        executor: Optional[ToolExecutor] = None,
    ) -> None:
        self.registry = registry or tool_registry
        self.executor = executor or tool_executor

    def audit(
        self,
        required_capabilities: List[str],
    ) -> CapabilityAuditResult:
        """Audit required capabilities against the registered tool registry."""

        normalized: List[str] = []

        for capability in required_capabilities:
            value = capability.strip().lower()

            if value and value not in normalized:
                normalized.append(value)

        matches: List[CapabilityMatch] = []
        available: List[str] = []
        missing: List[str] = []
        recommended_tools: List[str] = []

        for capability in normalized:
            if capability in INTERNAL_CAPABILITIES:
                matches.append(
                    CapabilityMatch(
                        capability=capability,
                        available=True,
                        matching_tools=[],
                    )
                )
                available.append(capability)
                continue

            tools: List[ToolDefinition] = (
                self.registry.find_by_capability(capability)
            )

            enabled_tools = [
                tool
                for tool in tools
                if tool.enabled and self.executor.has_implementation(tool.name)
            ]

            tool_names = [
                tool.name
                for tool in enabled_tools
            ]

            match = CapabilityMatch(
                capability=capability,
                available=bool(enabled_tools),
                matching_tools=tool_names,
            )

            matches.append(match)

            if enabled_tools:
                available.append(capability)

                for tool in enabled_tools:
                    if tool.name not in recommended_tools:
                        recommended_tools.append(tool.name)
            else:
                missing.append(capability)

        return CapabilityAuditResult(
            required_capabilities=normalized,
            matches=matches,
            available_capabilities=available,
            missing_capabilities=missing,
            recommended_tools=recommended_tools,
        )


capability_auditor = CapabilityAuditor()
