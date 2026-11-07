from datetime import datetime, timezone
from typing import Any, Dict, Optional

from app.core.models import Project


class EngineState:
    """Central runtime state for the Auto Engine."""

    def __init__(self):
        self.current_project: Optional[Project] = None
        self.active_agent: Optional[str] = None
        self.last_action: Optional[str] = None
        self.last_error: Optional[str] = None
        self.context: Dict[str, Any] = {}
        self.started_at = datetime.now(timezone.utc).isoformat()

    def set_project(self, project: Project) -> None:
        self.current_project = project
        self.context["project_id"] = project.project_id

    def set_agent(self, agent_name: str) -> None:
        self.active_agent = agent_name

    def set_action(self, action: str) -> None:
        self.last_action = action

    def set_error(self, error: str) -> None:
        self.last_error = error

    def clear_error(self) -> None:
        self.last_error = None

    def get_project(self) -> Optional[Project]:
        return self.current_project

    def snapshot(self) -> Dict[str, Any]:
        return {
            "project_id": (
                self.current_project.project_id
                if self.current_project
                else None
            ),
            "active_agent": self.active_agent,
            "last_action": self.last_action,
            "last_error": self.last_error,
            "context": self.context.copy(),
            "started_at": self.started_at,
        }


engine_state = EngineState()
