"""Capability discovery and execution-readiness audit for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.tools.registry import ToolDefinition, ToolRegistry, tool_registry
from app.tools.executor import ToolExecutor, tool_executor


INTERNAL_CAPABILITIES = {
    "ui_ux_design",
    "digital_marketing",
    "interior_design",
}


@dataclass
class CapabilityMatch:
    """Audit result for one required capability."""

    capability: str
    available: bool
    matching_tools: List[str] = field(default_factory=list)
    execution_status: str = "missing"
    production_ready: bool = False
    simulated_tools: List[str] = field(default_factory=list)
    local_only_tools: List[str] = field(default_factory=list)
    provider_unconfigured_tools: List[str] = field(default_factory=list)
    unverified_tools: List[str] = field(default_factory=list)


@dataclass
class CapabilityAuditResult:
    """Callable availability and production-readiness assessment."""

    required_capabilities: List[str] = field(default_factory=list)
    matches: List[CapabilityMatch] = field(default_factory=list)
    available_capabilities: List[str] = field(default_factory=list)
    missing_capabilities: List[str] = field(default_factory=list)
    recommended_tools: List[str] = field(default_factory=list)
    simulated_capabilities: List[str] = field(default_factory=list)
    local_only_capabilities: List[str] = field(default_factory=list)
    provider_unconfigured_capabilities: List[str] = field(default_factory=list)
    unverified_capabilities: List[str] = field(default_factory=list)
    production_ready_capabilities: List[str] = field(default_factory=list)
    production_missing_capabilities: List[str] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        """Backward-compatible callable-availability result."""
        return not self.missing_capabilities

    @property
    def production_complete(self) -> bool:
        """True only when every required capability is verified ready."""
        return not self.production_missing_capabilities


class CapabilityAuditor:
    """Distinguish callable tools from production-ready capabilities."""

    name = "capability_auditor"

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        executor: Optional[ToolExecutor] = None,
    ) -> None:
        self.registry = registry or tool_registry
        self.executor = executor or tool_executor

    def audit(self, required_capabilities: List[str]) -> CapabilityAuditResult:
        normalized: List[str] = []
        for capability in required_capabilities:
            value = capability.strip().lower()
            if value and value not in normalized:
                normalized.append(value)

        matches: List[CapabilityMatch] = []
        available: List[str] = []
        missing: List[str] = []
        recommended_tools: List[str] = []
        simulated: List[str] = []
        local_only: List[str] = []
        provider_unconfigured: List[str] = []
        unverified: List[str] = []
        production_ready: List[str] = []
        production_missing: List[str] = []

        for capability in normalized:
            if capability in INTERNAL_CAPABILITIES:
                matches.append(CapabilityMatch(
                    capability=capability,
                    available=True,
                    execution_status="internal_specialist",
                    production_ready=True,
                ))
                available.append(capability)
                production_ready.append(capability)
                continue

            tools: List[ToolDefinition] = self.registry.find_by_capability(
                capability
            )
            enabled_tools = [
                tool for tool in tools
                if tool.enabled and self.executor.has_implementation(tool.name)
            ]

            tool_names = [tool.name for tool in enabled_tools]
            simulated_tools = [
                tool.name for tool in enabled_tools
                if str(tool.metadata.get("execution_status", "")).lower()
                in {"simulated", "reference", "local_simulation"}
            ]
            local_only_tools = [
                tool.name for tool in enabled_tools
                if str(tool.metadata.get("execution_status", "")).lower()
                in {"local_only", "local_validator"}
            ]
            provider_unconfigured_tools = [
                tool.name for tool in enabled_tools
                if str(tool.metadata.get("execution_status", "")).lower()
                in {"provider_unconfigured", "provider_config_required"}
            ]
            ready_tools = [
                tool.name for tool in enabled_tools
                if str(tool.metadata.get("production_ready", "")).lower()
                in {"true", "yes", "1"}
            ]
            unverified_tools = [
                tool.name for tool in enabled_tools
                if tool.name not in simulated_tools
                and tool.name not in local_only_tools
                and tool.name not in provider_unconfigured_tools
                and tool.name not in ready_tools
            ]

            if ready_tools:
                status = "production_ready"
            elif simulated_tools and not local_only_tools and not unverified_tools:
                status = "simulated"
            elif local_only_tools and not simulated_tools and not provider_unconfigured_tools and not unverified_tools:
                status = "local_only"
            elif provider_unconfigured_tools and not simulated_tools and not local_only_tools and not unverified_tools:
                status = "provider_unconfigured"
            elif enabled_tools:
                status = "callable_unverified"
            else:
                status = "missing"

            is_production_ready = bool(ready_tools)
            matches.append(CapabilityMatch(
                capability=capability,
                available=bool(enabled_tools),
                matching_tools=tool_names,
                execution_status=status,
                production_ready=is_production_ready,
                simulated_tools=simulated_tools,
                local_only_tools=local_only_tools,
                provider_unconfigured_tools=provider_unconfigured_tools,
                unverified_tools=unverified_tools,
            ))

            if enabled_tools:
                available.append(capability)
                for tool in enabled_tools:
                    if tool.name not in recommended_tools:
                        recommended_tools.append(tool.name)
            else:
                missing.append(capability)

            if is_production_ready:
                production_ready.append(capability)
            else:
                production_missing.append(capability)

            if simulated_tools:
                simulated.append(capability)
            if local_only_tools:
                local_only.append(capability)
            if provider_unconfigured_tools:
                provider_unconfigured.append(capability)
            if unverified_tools:
                unverified.append(capability)

        return CapabilityAuditResult(
            required_capabilities=normalized,
            matches=matches,
            available_capabilities=available,
            missing_capabilities=missing,
            recommended_tools=recommended_tools,
            simulated_capabilities=simulated,
            local_only_capabilities=local_only,
            provider_unconfigured_capabilities=provider_unconfigured,
            unverified_capabilities=unverified,
            production_ready_capabilities=production_ready,
            production_missing_capabilities=production_missing,
        )


capability_auditor = CapabilityAuditor()
