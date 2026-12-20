"""Provider-neutral backend contracts for analytics execution."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Protocol, Set


@dataclass(frozen=True)
class BackendAvailability:
    """Runtime availability result for an analytics backend."""

    available: bool
    reason: str = ""
    missing_requirements: tuple[str, ...] = ()


class AnalyticsBackend(Protocol):
    """Contract implemented by each analytics execution backend."""

    name: str
    supported_operations: Set[str]

    def availability(self) -> BackendAvailability:
        ...

    def execute(self, operation: str, **kwargs: Any) -> Dict[str, Any]:
        ...


class AnalyticsBackendRegistry:
    """Register and discover concrete analytics backend implementations."""

    def __init__(self) -> None:
        self._backends: Dict[str, AnalyticsBackend] = {}

    def register(self, backend: AnalyticsBackend) -> None:
        name = getattr(backend, "name", None)
        operations = getattr(backend, "supported_operations", None)

        if not isinstance(name, str) or not name.strip():
            raise ValueError("Analytics backend must have a non-empty name.")
        if name in self._backends:
            raise ValueError(f"Analytics backend is already registered: {name}")
        if not isinstance(operations, (set, frozenset)) or not operations:
            raise ValueError(
                f"Analytics backend {name} must declare supported operations."
            )
        if not callable(getattr(backend, "availability", None)):
            raise TypeError("Analytics backend must implement availability().")
        if not callable(getattr(backend, "execute", None)):
            raise TypeError("Analytics backend must implement execute().")

        self._backends[name] = backend

    def get(self, name: str) -> Optional[AnalyticsBackend]:
        return self._backends.get(name)

    def candidates(self, operation: str) -> List[AnalyticsBackend]:
        return [
            backend
            for backend in self._backends.values()
            if operation in backend.supported_operations
        ]

    def names(self) -> List[str]:
        return list(self._backends)
