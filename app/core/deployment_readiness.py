"""Controlled production-readiness state management for Auto Engine."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict

from app.core.models import Project
from app.memory.project_memory import ProjectMemory


class DeploymentReadinessManager:
    """Record and persist controlled production-readiness evidence."""

    ALLOWED_FIELDS = {
        "qa_validation",
        "client_acceptance",
        "provider_configuration",
        "secure_credentials",
        "monitoring_logging",
    }

    REQUIRED_SOURCE_TOKENS = {
        "qa_validation": ("qa",),
        "client_acceptance": ("client",),
        "provider_configuration": ("provider", "integration"),
        "secure_credentials": ("credential", "security"),
        "monitoring_logging": ("monitoring", "operations"),
    }

    def __init__(self, memory: ProjectMemory | None = None) -> None:
        self.memory = memory or ProjectMemory()

    def set_readiness(
        self,
        project: Project,
        field: str,
        value: bool,
        source: str,
        evidence: str = "",
    ) -> Dict[str, Any]:
        """Record one readiness condition and persist the project."""

        if field not in self.ALLOWED_FIELDS:
            raise ValueError(
                f"Unsupported deployment-readiness field: {field}"
            )

        if not isinstance(value, bool):
            raise TypeError("Readiness value must be a boolean.")

        if not source or not source.strip():
            raise ValueError("Readiness source is required.")

        normalized_source = source.strip().lower()
        allowed_tokens = self.REQUIRED_SOURCE_TOKENS[field]

        if value and not any(
            token in normalized_source
            for token in allowed_tokens
        ):
            raise ValueError(
                f"Readiness source is not valid for {field}: {source}"
            )

        timestamp = datetime.now(timezone.utc).isoformat()

        project.deployment_readiness[field] = value

        history = project.deployment_readiness.setdefault("history", [])
        history.append(
            {
                "field": field,
                "value": value,
                "source": source,
                "evidence": evidence,
                "timestamp": timestamp,
            }
        )

        self.memory.save_project(project)

        self.memory.record_event(
            project.project_id,
            event_type="deployment_readiness_updated",
            details={
                "field": field,
                "value": value,
                "source": source,
                "evidence": evidence,
                "timestamp": timestamp,
            },
        )

        return dict(project.deployment_readiness)
