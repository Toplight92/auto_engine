"""Analytics backend contracts and routing."""

from app.core.analytics.backends import (
    AnalyticsBackend,
    AnalyticsBackendRegistry,
    BackendAvailability,
)
from app.core.analytics.router import AnalyticsRouter

__all__ = [
    "AnalyticsBackend",
    "AnalyticsBackendRegistry",
    "AnalyticsRouter",
    "BackendAvailability",
]
