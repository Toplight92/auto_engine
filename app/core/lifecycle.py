"""Project lifecycle state management for Auto Engine."""

from __future__ import annotations

from typing import Dict, Optional

from app.core.models import Project
from app.core.state import EngineState, engine_state
from app.memory.project_memory import ProjectMemory


class ProjectLifecycle:
    """Manage the high-level lifecycle state of a project."""

    ACTIVE = "active"
    READY_FOR_FINAL_REVIEW = "ready_for_final_review"
    BLOCKED_FOR_DEPLOYMENT = "blocked_for_deployment"
    AUTHORIZED_FOR_DEPLOYMENT = "authorized_for_deployment"
    DEPLOYMENT_SIMULATED = "deployment_simulated"
    DESIGN_HANDOFF_COMPLETED = "design_handoff_completed"
    MARKETING_HANDOFF_COMPLETED = "marketing_handoff_completed"
    INTERIOR_HANDOFF_COMPLETED = "interior_handoff_completed"
    AWAITING_SERVICE_EXECUTION = "awaiting_service_execution"
    SERVICE_COMPLETED = "service_completed"
    DEPLOYED = "deployed"

    TERMINAL_STATES = {
        DESIGN_HANDOFF_COMPLETED,
        MARKETING_HANDOFF_COMPLETED,
        INTERIOR_HANDOFF_COMPLETED,
        SERVICE_COMPLETED,
        DEPLOYED,
    }

    ALLOWED_TRANSITIONS = {
        ACTIVE: {
            ACTIVE,
            READY_FOR_FINAL_REVIEW,
        },
        READY_FOR_FINAL_REVIEW: {
            READY_FOR_FINAL_REVIEW,
            BLOCKED_FOR_DEPLOYMENT,
            AUTHORIZED_FOR_DEPLOYMENT,
            DESIGN_HANDOFF_COMPLETED,
            MARKETING_HANDOFF_COMPLETED,
            INTERIOR_HANDOFF_COMPLETED,
            AWAITING_SERVICE_EXECUTION,
            SERVICE_COMPLETED,
        },
        AWAITING_SERVICE_EXECUTION: {
            AWAITING_SERVICE_EXECUTION,
            DESIGN_HANDOFF_COMPLETED,
            MARKETING_HANDOFF_COMPLETED,
            INTERIOR_HANDOFF_COMPLETED,
            SERVICE_COMPLETED,
            READY_FOR_FINAL_REVIEW,
        },
        BLOCKED_FOR_DEPLOYMENT: {
            BLOCKED_FOR_DEPLOYMENT,
            READY_FOR_FINAL_REVIEW,
        },
        AUTHORIZED_FOR_DEPLOYMENT: {
            AUTHORIZED_FOR_DEPLOYMENT,
            DEPLOYMENT_SIMULATED,
            DEPLOYED,
        },
        DEPLOYMENT_SIMULATED: {
            DEPLOYMENT_SIMULATED,
        },
        DEPLOYED: set(),
    }

    def __init__(
        self,
        state: Optional[EngineState] = None,
        project_memory: Optional[ProjectMemory] = None,
    ) -> None:
        self.state = state or engine_state
        self.project_memory = project_memory or ProjectMemory()

    def get_status(self, project: Project) -> str:
        """Return the current lifecycle status."""
        return project.status

    def transition(
        self,
        project: Project,
        new_status: str,
    ) -> Project:
        """Transition a project to a new lifecycle status."""

        allowed = {
            self.ACTIVE,
            self.READY_FOR_FINAL_REVIEW,
            self.BLOCKED_FOR_DEPLOYMENT,
            self.AUTHORIZED_FOR_DEPLOYMENT,
            self.DEPLOYMENT_SIMULATED,
            self.DESIGN_HANDOFF_COMPLETED,
            self.MARKETING_HANDOFF_COMPLETED,
            self.INTERIOR_HANDOFF_COMPLETED,
            self.AWAITING_SERVICE_EXECUTION,
            self.SERVICE_COMPLETED,
            self.DEPLOYED,
        }

        if new_status not in allowed:
            raise ValueError(
                f"Unknown project lifecycle status: {new_status}"
            )

        current_status = project.status

        if current_status == self.DEPLOYED:
            raise RuntimeError(
                "A deployed project cannot transition to another lifecycle state."
            )

        allowed_next = self.ALLOWED_TRANSITIONS.get(current_status, set())

        if new_status not in allowed_next:
            raise RuntimeError(
                f"Invalid lifecycle transition: "
                f"{current_status} -> {new_status}"
            )

        project.status = new_status

        self.state.set_action(
            f"project_lifecycle:{current_status}->{new_status}"
        )

        self.project_memory.record_event(
            project.project_id,
            event_type="project_lifecycle_transition",
            details={
                "from_status": current_status,
                "to_status": new_status,
                "stage": project.current_stage,
            },
        )

        return project

    def mark_active(self, project: Project) -> Project:
        """Mark a project as actively being engineered."""
        return self.transition(project, self.ACTIVE)

    def mark_ready_for_final_review(
        self,
        project: Project,
    ) -> Project:
        """Mark a project as ready for final client review."""
        return self.transition(
            project,
            self.READY_FOR_FINAL_REVIEW,
        )

    def mark_blocked_for_deployment(
        self,
        project: Project,
    ) -> Project:
        """Mark a project as blocked from deployment."""
        return self.transition(
            project,
            self.BLOCKED_FOR_DEPLOYMENT,
        )

    def mark_authorized_for_deployment(
        self,
        project: Project,
    ) -> Project:
        """Mark a project as authorized for deployment."""
        return self.transition(
            project,
            self.AUTHORIZED_FOR_DEPLOYMENT,
        )

    def mark_service_completed(self, project: Project) -> Project:
        """Mark a non-deployment service complete after verified execution and acceptance."""
        return self.transition(
            project,
            self.SERVICE_COMPLETED,
        )

    def mark_awaiting_service_execution(self, project: Project) -> Project:
        """Keep specialist work open until real platform execution is evidenced."""
        return self.transition(
            project,
            self.AWAITING_SERVICE_EXECUTION,
        )

    def mark_design_handoff_completed(
        self,
        project: Project,
    ) -> Project:
        """Mark a design project whose handoff package is complete."""
        return self.transition(
            project,
            self.DESIGN_HANDOFF_COMPLETED,
        )

    def mark_marketing_handoff_completed(
        self,
        project: Project,
    ) -> Project:
        """Mark a Digital Marketing project whose handoff package is complete."""
        return self.transition(
            project,
            self.MARKETING_HANDOFF_COMPLETED,
        )

    def mark_interior_handoff_completed(
        self,
        project: Project,
    ) -> Project:
        """Mark an Interior Design project whose handoff package is complete."""
        return self.transition(
            project,
            self.INTERIOR_HANDOFF_COMPLETED,
        )

    def mark_deployment_simulated(
        self,
        project: Project,
    ) -> Project:
        """Mark a project whose deployment was successfully simulated."""
        return self.transition(
            project,
            self.DEPLOYMENT_SIMULATED,
        )

    def mark_deployed(
        self,
        project: Project,
    ) -> Project:
        """Mark a project as deployed.

        This method only changes lifecycle state. The current Auto Engine
        deployment executor does not call it because real deployment is
        disabled.
        """
        return self.transition(project, self.DEPLOYED)

    def snapshot(self, project: Project) -> Dict[str, str]:
        """Return a compact lifecycle snapshot."""
        return {
            "project_id": project.project_id,
            "status": project.status,
            "stage": project.current_stage,
        }


project_lifecycle = ProjectLifecycle()
