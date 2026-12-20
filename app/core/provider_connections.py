"""Provider connection and authorization planning contracts.

Only adapters with a real registered implementation belong in this registry.
This module does not store credentials or perform provider operations; it resolves
which account principal must authorize an adapter and which scopes are required.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Dict, List, Literal, Optional


ConnectionOwner = Literal["engine_owner", "client"]
ConnectionStatus = Literal["active", "pending", "revoked", "expired"]
ExecutionMethod = Literal["api", "browser", "local", "manual"]


def _required_text(value: str, field_name: str, max_length: int = 200) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_length:
        raise ValueError(f"{field_name} must be a non-empty string of at most {max_length} characters.")
    return value.strip()


@dataclass(frozen=True)
class ProviderAdapterProfile:
    """A provider adapter's real, implemented execution contract."""

    provider: str
    adapter_id: str
    implementation_ref: str
    capabilities: List[str]
    operations: List[str]
    execution_methods: List[ExecutionMethod]
    required_scopes: List[str] = field(default_factory=list)
    production_ready: bool = False

    def validate(self) -> None:
        _required_text(self.provider, "provider", 120)
        _required_text(self.adapter_id, "adapter_id", 120)
        _required_text(self.implementation_ref, "implementation_ref", 300)
        if not self.capabilities or not self.operations or not self.execution_methods:
            raise ValueError("An adapter must declare capabilities, operations, and execution methods.")
        if any(method not in {"api", "browser", "local", "manual"} for method in self.execution_methods):
            raise ValueError("Unsupported provider execution method.")
        for collection_name, values in (
            ("capabilities", self.capabilities),
            ("operations", self.operations),
            ("required_scopes", self.required_scopes),
        ):
            if len(values) != len(set(values)) or any(
                not isinstance(item, str) or not item.strip() or len(item) > 160
                for item in values
            ):
                raise ValueError(f"{collection_name} must contain unique, non-empty strings.")


@dataclass(frozen=True)
class ProviderConnection:
    """Non-secret metadata for an owner- or client-controlled provider account."""

    connection_id: str
    provider: str
    owner: ConnectionOwner
    account_ref: str
    auth_method: str
    execution_method: ExecutionMethod
    granted_scopes: List[str]
    secret_ref: str
    status: ConnectionStatus = "active"
    workspace_ref: str = ""

    def validate(self) -> None:
        for name, value, limit in (
            ("connection_id", self.connection_id, 160),
            ("provider", self.provider, 120),
            ("account_ref", self.account_ref, 240),
            ("auth_method", self.auth_method, 80),
            ("secret_ref", self.secret_ref, 300),
        ):
            _required_text(value, name, limit)
        if self.owner not in {"engine_owner", "client"}:
            raise ValueError("Connection owner must be engine_owner or client.")
        if self.status not in {"active", "pending", "revoked", "expired"}:
            raise ValueError("Unsupported provider connection status.")
        if self.execution_method not in {"api", "browser", "local", "manual"}:
            raise ValueError("Unsupported provider connection execution method.")
        if len(self.granted_scopes) != len(set(self.granted_scopes)):
            raise ValueError("Granted scopes must be unique.")
        if any(not isinstance(scope, str) or not scope.strip() for scope in self.granted_scopes):
            raise ValueError("Granted scopes must be non-empty strings.")


@dataclass(frozen=True)
class ProviderAuthorizationRequest:
    """A request directed to the correct account owner, without credential data."""

    provider: str
    requested_by: ConnectionOwner
    account_owner: ConnectionOwner
    purpose: str
    required_scopes: List[str]
    missing_scopes: List[str]
    connection_id: str = ""


@dataclass(frozen=True)
class ProviderExecutionResolution:
    """Decision from matching a capability to a real adapter and account."""

    status: Literal["ready", "authorization_required", "provider_unavailable"]
    provider: str
    capability: str
    operation: str
    account_owner: ConnectionOwner
    execution_method: str = ""
    adapter_id: str = ""
    connection_id: str = ""
    authorization_request: Optional[ProviderAuthorizationRequest] = None
    reason: str = ""

    def to_record(self) -> Dict[str, object]:
        return asdict(self)


class ProviderConnectionRegistry:
    """Resolve provider adapters and account connections without secret exposure."""

    def __init__(self) -> None:
        self._adapters: Dict[str, ProviderAdapterProfile] = {}
        self._connections: Dict[str, ProviderConnection] = {}

    def register_adapter(self, adapter: ProviderAdapterProfile) -> None:
        adapter.validate()
        key = adapter.provider.casefold()
        if key in self._adapters:
            raise ValueError(f"Provider adapter already registered: {adapter.provider}")
        self._adapters[key] = adapter

    def register_connection(self, connection: ProviderConnection) -> None:
        connection.validate()
        if connection.connection_id in self._connections:
            raise ValueError(f"Provider connection already registered: {connection.connection_id}")
        if connection.provider.casefold() not in self._adapters:
            raise ValueError("Cannot register a connection without a registered provider adapter.")
        adapter = self._adapters[connection.provider.casefold()]
        if connection.execution_method not in adapter.execution_methods:
            raise ValueError("Connection execution method is not supported by the provider adapter.")
        self._connections[connection.connection_id] = connection

    def resolve(
        self,
        *,
        provider: str,
        capability: str,
        operation: str,
        account_owner: ConnectionOwner,
        purpose: str,
        requested_by: ConnectionOwner = "engine_owner",
    ) -> ProviderExecutionResolution:
        """Resolve one explicit account owner; never silently switch account ownership."""
        provider = _required_text(provider, "provider", 120)
        capability = _required_text(capability, "capability", 160)
        operation = _required_text(operation, "operation", 160)
        purpose = _required_text(purpose, "purpose", 500)
        if account_owner not in {"engine_owner", "client"}:
            raise ValueError("An explicit account_owner of engine_owner or client is required.")
        if requested_by not in {"engine_owner", "client"}:
            raise ValueError("requested_by must be engine_owner or client.")

        adapter = self._adapters.get(provider.casefold())
        if adapter is None:
            return ProviderExecutionResolution(
                status="provider_unavailable", provider=provider, capability=capability,
                operation=operation, account_owner=account_owner,
                reason="No real provider adapter is registered; do not claim this provider is connected.",
            )
        if capability not in adapter.capabilities or operation not in adapter.operations:
            return ProviderExecutionResolution(
                status="provider_unavailable", provider=provider, capability=capability,
                operation=operation, account_owner=account_owner, adapter_id=adapter.adapter_id,
                reason="The registered adapter does not implement this capability and operation.",
            )

        candidates = [
            item for item in self._connections.values()
            if item.provider.casefold() == provider.casefold()
            and item.owner == account_owner
            and item.status == "active"
            and item.execution_method in adapter.execution_methods
        ]
        candidates.sort(key=lambda item: item.connection_id)
        for connection in candidates:
            missing = sorted(set(adapter.required_scopes) - set(connection.granted_scopes))
            if not missing:
                return ProviderExecutionResolution(
                    status="ready", provider=provider, capability=capability,
                    operation=operation, account_owner=account_owner,
                    execution_method=connection.execution_method, adapter_id=adapter.adapter_id,
                    connection_id=connection.connection_id,
                )
            return ProviderExecutionResolution(
                status="authorization_required", provider=provider, capability=capability,
                operation=operation, account_owner=account_owner, adapter_id=adapter.adapter_id,
                connection_id=connection.connection_id,
                authorization_request=ProviderAuthorizationRequest(
                    provider=provider, requested_by=requested_by, account_owner=account_owner,
                    purpose=purpose, required_scopes=list(adapter.required_scopes),
                    missing_scopes=missing, connection_id=connection.connection_id,
                ),
                reason="The selected account connection is missing required scopes.",
            )

        return ProviderExecutionResolution(
            status="authorization_required", provider=provider, capability=capability,
            operation=operation, account_owner=account_owner, adapter_id=adapter.adapter_id,
            authorization_request=ProviderAuthorizationRequest(
                provider=provider, requested_by=requested_by, account_owner=account_owner,
                purpose=purpose, required_scopes=list(adapter.required_scopes),
                missing_scopes=sorted(adapter.required_scopes),
            ),
            reason="The selected account owner must connect or authorize an account.",
        )

    def get_connection(self, connection_id: str) -> Optional[ProviderConnection]:
        return self._connections.get(connection_id)

    def list_connections(self) -> List[ProviderConnection]:
        return list(self._connections.values())
