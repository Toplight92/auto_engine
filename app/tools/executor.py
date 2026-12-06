"""Controlled tool execution layer for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Optional

from app.tools.registry import ToolRegistry, tool_registry
from app.upgrade.approval_manager import (
    ApprovalManager,
    approval_manager as default_approval_manager,
)
from app.upgrade.sandboxed_implementation import SandboxedArtifactImplementation


@dataclass(frozen=True)
class ToolApproval:
    """Structured authorization for one approval-gated tool execution."""

    tool_name: str
    status: str
    approved_by: str
    scope: str = "execute"
    reason: str = ""

    def is_valid_for(self, tool_name: str) -> bool:
        """Return True only when approval is explicitly bound to this tool."""

        return (
            self.tool_name == tool_name
            and self.status.strip().lower() == "approved"
            and bool(self.approved_by.strip())
            and self.scope.strip().lower() == "execute"
        )


@dataclass(frozen=True)
class ImplementationApproval:
    """Structured authorization for one digest-bound implementation change."""

    tool_name: str
    status: str
    approved_by: str
    scope: str = "register"
    reason: str = ""
    approval_request_id: str = ""
    version: str = ""
    artifact_digest: str = ""

    def is_valid_for(self, tool_name: str) -> bool:
        """Check local claims; the approval ledger verifies the recorded decision."""

        return (
            self.tool_name == tool_name
            and self.status.strip().lower() == "approved"
            and bool(self.approved_by.strip())
            and self.scope.strip().lower() == "register"
            and bool(self.approval_request_id.strip())
            and bool(self.version.strip())
            and bool(self.artifact_digest.strip())
        )


@dataclass
class ToolExecutionResult:
    """Structured result from a tool execution attempt."""

    success: bool
    tool_name: str
    output: Any = None
    error: Optional[str] = None
    requires_approval: bool = False
    approval_granted: bool = False
    metadata: Dict[str, Any] = field(default_factory=dict)


class ToolExecutor:
    """Execute only explicitly registered callable tools."""

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        approval_manager: Optional[ApprovalManager] = None,
    ) -> None:
        self.registry = registry or tool_registry
        self.approval_manager = approval_manager or default_approval_manager
        self._implementations: Dict[str, Callable[..., Any]] = {}

    def register_implementation(
        self,
        tool_name: str,
        implementation: Callable[..., Any],
        *,
        replace: bool = False,
        approval: Optional[ImplementationApproval] = None,
    ) -> None:
        """Attach a callable implementation to a registered tool.

        Existing implementations require an explicit replacement request.
        Protected tool implementations additionally require explicit
        implementation-registration authorization.
        """

        tool = self.registry.get(tool_name)

        if tool is None:
            raise ValueError(
                f"Cannot register implementation for unknown tool: {tool_name}"
            )

        if not callable(implementation):
            raise TypeError("Tool implementation must be callable.")

        existing = self._implementations.get(tool_name)

        if existing is not None and not replace:
            raise ValueError(
                f"Implementation already exists for tool: {tool_name}. "
                "Use replace=True for an intentional replacement."
            )

        requires_lifecycle_approval = (
            tool.metadata.get("implementation_status") == "not_registered"
            or tool.metadata.get("activation_status") == "pending_human_approval"
        )
        requires_protected_replacement_approval = (
            existing is not None and tool.protected
        )

        if requires_lifecycle_approval and not isinstance(
            implementation,
            SandboxedArtifactImplementation,
        ):
            raise TypeError(
                "Generated capabilities must use SandboxedArtifactImplementation; "
                "host-process callables are not accepted."
            )

        if requires_lifecycle_approval:
            expected_wrapper_values = {
                "tool_name": tool_name,
                "capability": tool.metadata.get("artifact_capability"),
                "version": tool.metadata.get("artifact_version"),
                "artifact_digest": tool.metadata.get("artifact_digest"),
                "approval_request_id": tool.metadata.get("approval_request_id"),
            }
            if any(
                getattr(implementation, field) != expected
                for field, expected in expected_wrapper_values.items()
            ):
                raise PermissionError(
                    "Sandboxed implementation does not match the registered artifact metadata."
                )

        if requires_lifecycle_approval or requires_protected_replacement_approval:
            expected_action = (
                "replace_implementation"
                if existing is not None
                else "register_implementation"
            )
            if (
                approval is None
                or not approval.is_valid_for(tool_name)
                or not self.approval_manager.is_approved_for(
                    approval.approval_request_id,
                    action=expected_action,
                    target=tool_name,
                    version=approval.version,
                    artifact_digest=approval.artifact_digest,
                    approved_by=approval.approved_by,
                )
            ):
                raise PermissionError(
                    "A matching, durable human approval decision is required "
                    f"before registering or replacing this implementation: {tool_name}"
                )

        self._implementations[tool_name] = implementation

    def execute(
        self,
        tool_name: str,
        *,
        approval: Optional[ToolApproval] = None,
        **kwargs: Any,
    ) -> ToolExecutionResult:
        """Execute a registered tool under registry and approval controls."""

        if "approval_granted" in kwargs:
            raise TypeError(
                "approval_granted is no longer accepted; use ToolApproval."
            )

        tool = self.registry.get(tool_name)

        if tool is None:
            return ToolExecutionResult(
                success=False,
                tool_name=tool_name,
                error="Unknown tool.",
            )

        if not tool.enabled:
            return ToolExecutionResult(
                success=False,
                tool_name=tool_name,
                error="Tool is disabled.",
            )

        if tool.requires_approval:
            if approval is None or not approval.is_valid_for(tool_name):
                return ToolExecutionResult(
                    success=False,
                    tool_name=tool_name,
                    error="Valid human approval is required before this tool can execute.",
                    requires_approval=True,
                    approval_granted=False,
                )

        implementation = self._implementations.get(tool_name)

        if implementation is None:
            return ToolExecutionResult(
                success=False,
                tool_name=tool_name,
                error="No implementation is registered for this tool.",
                requires_approval=tool.requires_approval,
                approval_granted=bool(approval and approval.is_valid_for(tool_name)),
            )

        try:
            if isinstance(implementation, SandboxedArtifactImplementation):
                output = implementation(
                    execution_approval=approval,
                    **kwargs,
                )
            else:
                output = implementation(**kwargs)

            approval_valid = bool(
                approval and approval.is_valid_for(tool_name)
            )
            declared_failure = (
                isinstance(output, dict) and output.get("success") is False
            )

            return ToolExecutionResult(
                success=not declared_failure,
                tool_name=tool_name,
                output=output,
                error=(
                    str(output.get("error") or output.get("message") or "Tool reported an unsuccessful result.")
                    if declared_failure else None
                ),
                requires_approval=tool.requires_approval,
                approval_granted=approval_valid,
                metadata={
                    "approval": {
                        "approved_by": approval.approved_by,
                        "scope": approval.scope,
                        "reason": approval.reason,
                    }
                }
                if approval_valid and approval is not None
                else {},
            )

        except Exception:
            return ToolExecutionResult(
                success=False,
                tool_name=tool_name,
                error="Tool execution failed.",
                requires_approval=tool.requires_approval,
                approval_granted=bool(
                    approval and approval.is_valid_for(tool_name)
                ),
            )

    def has_implementation(self, tool_name: str) -> bool:
        """Check whether a registered tool has an implementation."""

        return tool_name in self._implementations


tool_executor = ToolExecutor()

from app.tools.implementations.http_api import register_http_api_implementation
from app.tools.implementations.file_manager import register_file_manager_implementations
from app.tools.implementations.browser_automation import (
    register_browser_automation_implementation,
)
from app.tools.implementations.data_analysis import register_data_analysis_implementation
from app.tools.implementations.foundational import (
    register_foundational_implementations,
)

register_http_api_implementation(tool_executor)
register_file_manager_implementations(tool_executor)
register_browser_automation_implementation(tool_executor)
register_foundational_implementations(tool_executor)
register_data_analysis_implementation(tool_executor)
