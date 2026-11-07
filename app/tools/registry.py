"""Tool registry for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class ToolDefinition:
    """Description of a tool available to Auto Engine."""

    name: str
    description: str
    category: str
    capabilities: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    enabled: bool = True
    requires_approval: bool = False
    protected: bool = False
    metadata: Dict[str, str] = field(default_factory=dict)


class ToolRegistry:
    """Register and discover tools available to the engine."""

    def __init__(self) -> None:
        self._tools: Dict[str, ToolDefinition] = {}

    def register(
        self,
        tool: ToolDefinition,
        *,
        replace: bool = False,
    ) -> ToolDefinition:
        """Register a tool, requiring explicit replacement when needed."""

        if not tool.name.strip():
            raise ValueError("Tool name cannot be empty.")

        existing = self._tools.get(tool.name)

        if existing is not None:
            if existing.protected and not replace:
                raise PermissionError(
                    f"Protected tool cannot be replaced without explicit authorization: "
                    f"{tool.name}"
                )

            if not replace:
                raise ValueError(
                    f"Tool already exists: {tool.name}. "
                    "Use replace=True for an intentional replacement."
                )

        if existing is not None and existing.protected and not tool.protected:
            raise PermissionError(
                f"Protected status cannot be removed from tool: {tool.name}"
            )

        self._tools[tool.name] = tool
        return tool

    def unregister(self, name: str) -> bool:
        """Remove a registered tool unless it is protected."""

        tool = self._tools.get(name)

        if tool is None:
            return False

        if tool.protected:
            raise PermissionError(
                f"Protected tool cannot be unregistered: {name}"
            )

        del self._tools[name]
        return True

    def get(self, name: str) -> Optional[ToolDefinition]:
        """Return a tool by name."""

        return self._tools.get(name)

    def list_tools(self) -> List[ToolDefinition]:
        """Return all registered tools."""

        return list(self._tools.values())

    def find_by_category(
        self,
        category: str,
    ) -> List[ToolDefinition]:
        """Find tools belonging to a category."""

        return [
            tool
            for tool in self._tools.values()
            if tool.category == category
        ]

    def find_by_capability(
        self,
        capability: str,
    ) -> List[ToolDefinition]:
        """Find tools supporting a specific capability."""

        capability_lower = capability.lower()

        return [
            tool
            for tool in self._tools.values()
            if any(
                item.lower() == capability_lower
                for item in tool.capabilities
            )
        ]

    def enabled_tools(self) -> List[ToolDefinition]:
        """Return only currently enabled tools."""

        return [
            tool
            for tool in self._tools.values()
            if tool.enabled
        ]

    def can_use(self, name: str) -> bool:
        """Check whether a registered tool is currently enabled."""

        tool = self.get(name)

        return tool is not None and tool.enabled

    def requires_approval(self, name: str) -> bool:
        """Check whether using a tool requires human approval."""

        tool = self.get(name)

        if tool is None:
            return False

        return tool.requires_approval

    def clear(self) -> None:
        """Remove all unprotected tools while preserving protected tools."""

        protected_tools = {
            name: tool
            for name, tool in self._tools.items()
            if tool.protected
        }
        self._tools = protected_tools


tool_registry = ToolRegistry()
