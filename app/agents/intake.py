"""Client request intake agent for Auto Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


class IntakeAgent:
    """Normalize a raw client request into a structured ClientRequest."""

    name = "intake"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def process(
        self,
        description: str,
        client_name: str = "Unknown Client",
        source: str = "manual",
        data: Optional[list[dict]] = None,
        data_content: Optional[str | bytes] = None,
        data_format: Optional[str] = None,
        provider_account_owner: Optional[str] = None,
    ) -> ClientRequest:
        """Create a structured client request from raw input."""

        description = description.strip()
        client_name = (client_name or "").strip() or "Unknown Client"
        source = (source or "").strip() or "manual"

        request = ClientRequest(
            raw_request=description,
            client_name=client_name,
            source=source,
            submitted_at=datetime.now(timezone.utc).isoformat(),
            data=data,
            data_content=data_content,
            data_format=data_format,
            provider_account_owner=provider_account_owner,
        )

        self.state.set_agent(self.name)
        self.state.set_action("client_request_intake")

        return request


intake_agent = IntakeAgent()
