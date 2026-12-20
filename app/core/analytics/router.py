"""Resource-aware routing for analytics backend execution."""

from __future__ import annotations

from typing import Any, Dict, Optional

from app.core.analytics.backends import AnalyticsBackendRegistry


class AnalyticsRouter:
    """Choose an available backend without silently changing explicit requests."""

    def __init__(self, registry: AnalyticsBackendRegistry) -> None:
        self.registry = registry

    def execute(
        self,
        *,
        operation: str,
        backend: Optional[str] = None,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        if not isinstance(operation, str) or not operation.strip():
            raise ValueError("An analytics operation is required.")

        operation = operation.strip()
        requested_backend = backend.strip() if isinstance(backend, str) else None
        explicit_backend = bool(requested_backend and requested_backend.lower() != "auto")

        if explicit_backend:
            selected = self.registry.get(requested_backend)
            if selected is None:
                raise ValueError(
                    f"Requested analytics backend is not registered: {requested_backend}"
                )
            candidates = [selected]
            if operation not in selected.supported_operations:
                raise ValueError(
                    f"Backend {requested_backend} does not support operation: {operation}"
                )
        else:
            candidates = self.registry.candidates(operation)

        if not candidates:
            raise ValueError(
                f"No registered analytics backend supports operation: {operation}"
            )

        unavailable = []
        for candidate in candidates:
            status = candidate.availability()
            if not status.available:
                detail = status.reason or "Backend is unavailable."
                if status.missing_requirements:
                    detail += (
                        " Missing requirements: "
                        + ", ".join(status.missing_requirements)
                    )
                unavailable.append(f"{candidate.name}: {detail}")
                if explicit_backend:
                    raise RuntimeError(detail)
                continue

            result = candidate.execute(operation=operation, **kwargs)
            if not isinstance(result, dict):
                raise TypeError(
                    f"Analytics backend {candidate.name} must return a dictionary."
                )

            output = dict(result)
            output["execution_backend"] = candidate.name
            output["backend_available"] = True
            output["backend_selection"] = (
                "explicit" if explicit_backend else "automatic"
            )
            return output

        details = "; ".join(unavailable) or "No backend is currently available."
        raise RuntimeError(
            f"No available analytics backend can execute {operation}: {details}"
        )
