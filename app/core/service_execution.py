"""Evidence gates for real client service execution and delivery preferences.

Planning artifacts are not proof that work was performed in a client platform.
This module validates externally verifiable execution evidence before a
specialist service can be marked complete.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List


SERVICE_ROUTES = {
    "external_platform",
    "existing_system",
    "new_system",
    "local_analysis",
}


@dataclass(frozen=True)
class ClientDeliveryChannel:
    """One client-approved destination for completed work."""

    channel: str
    destination: str = ""
    platform: str = ""
    notes: str = ""

    def validate(self) -> None:
        allowed = {"custodian", "email", "platform", "other"}
        if self.channel not in allowed:
            raise ValueError(f"Unsupported client delivery channel: {self.channel}")
        if self.channel in {"email", "platform", "other"} and not self.destination.strip():
            raise ValueError(f"A destination is required for {self.channel} delivery.")
        if self.channel == "platform" and not self.platform.strip():
            raise ValueError("A platform name is required for platform delivery.")
        if len(self.destination) > 320 or len(self.platform) > 120 or len(self.notes) > 500:
            raise ValueError("Delivery preference fields exceed their allowed length.")


@dataclass(frozen=True)
class ClientDeliveryPreferences:
    """One or more client-selected delivery channels."""

    channels: List[ClientDeliveryChannel] = field(default_factory=list)

    def validate(self) -> None:
        if not self.channels:
            raise ValueError("At least one client delivery channel must be selected.")
        for channel in self.channels:
            channel.validate()
        identities = [(item.channel, item.destination.casefold(), item.platform.casefold())
                      for item in self.channels]
        if len(identities) != len(set(identities)):
            raise ValueError("Duplicate client delivery channels are not allowed.")

    def to_record(self) -> Dict[str, Any]:
        self.validate()
        return {"channels": [asdict(item) for item in self.channels]}


@dataclass(frozen=True)
class ServiceExecutionEvidence:
    """Evidence that the requested service was actually executed and checked."""

    route: str
    provider: str
    authorization_reference: str
    execution_reference: str
    verification_reference: str
    approval_reference: str = ""
    client_acceptance_reference: str = ""
    backup_reference: str = ""
    rollback_reference: str = ""
    provider_operation: str = ""
    provider_capability: str = ""
    provider_account_owner: str = ""
    provider_connection_id: str = ""
    provider_adapter_id: str = ""
    completed_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def validate(self) -> None:
        if self.route not in SERVICE_ROUTES:
            raise ValueError(f"Unsupported service execution route: {self.route}")
        required = {
            "provider": self.provider,
            "authorization_reference": self.authorization_reference,
            "execution_reference": self.execution_reference,
            "verification_reference": self.verification_reference,
        }
        missing = [name for name, value in required.items()
                   if not isinstance(value, str) or not value.strip()]
        if missing:
            raise ValueError("Missing service execution evidence: " + ", ".join(missing))
        if self.route == "external_platform":
            provider_fields = {
                "provider_operation": self.provider_operation,
                "provider_capability": self.provider_capability,
                "provider_account_owner": self.provider_account_owner,
                "provider_connection_id": self.provider_connection_id,
                "provider_adapter_id": self.provider_adapter_id,
            }
            missing_provider_fields = [name for name, value in provider_fields.items()
                                       if not isinstance(value, str) or not value.strip()]
            if missing_provider_fields:
                raise ValueError(
                    "Missing provider execution identity: "
                    + ", ".join(missing_provider_fields)
                )
        if self.route in {"existing_system", "new_system", "external_platform"}:
            if not self.approval_reference.strip():
                raise ValueError("Client pre-execution approval evidence is required for this route.")
            if not self.client_acceptance_reference.strip():
                raise ValueError("Client acceptance evidence is required before service completion.")
        if self.route == "existing_system":
            if not self.backup_reference.strip() or not self.rollback_reference.strip():
                raise ValueError("Existing-system changes require backup and rollback evidence.")
        if len(self.completed_at) > 64:
            raise ValueError("Invalid service execution completion timestamp.")

    def to_record(self) -> Dict[str, Any]:
        self.validate()
        return asdict(self)
