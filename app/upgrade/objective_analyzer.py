"""Objective decomposition into explicit capability and permission requirements.

This layer complements the domain classifier. It translates recognizable
objectives into functional capabilities without granting execution authority.
Unknown objectives remain explicitly unresolved instead of being guessed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Tuple


@dataclass(frozen=True)
class ObjectiveCapability:
    """One function Auto Engine must possess to complete an objective."""

    name: str
    purpose: str
    permission: str = "read"
    requires_user_approval: bool = False


@dataclass
class ObjectiveAnalysis:
    """Structured decomposition of a user objective."""

    objective: str
    platform: str = ""
    intent: str = ""
    capabilities: List[ObjectiveCapability] = field(default_factory=list)
    missing_context: List[str] = field(default_factory=list)
    confidence: float = 0.0
    needs_clarification: bool = False

    @property
    def required_capabilities(self) -> List[str]:
        return list(dict.fromkeys(item.name for item in self.capabilities))

    @property
    def approval_required_capabilities(self) -> List[str]:
        return [
            item.name for item in self.capabilities
            if item.requires_user_approval
        ]


class ObjectiveCapabilityAnalyzer:
    """Decompose supported objectives into functional requirements.

    The rules are intentionally transparent and conservative. This is the
    first-pass analyzer; model-assisted decomposition can later extend it,
    while the resulting capability and permission checks remain authoritative.
    """

    PLATFORM_RULES: Dict[str, Tuple[str, ...]] = {
        "linkedin": ("linkedin",),
        "instagram": ("instagram",),
        "facebook": ("facebook",),
        "x": ("twitter", " x ", " x.com"),
        "youtube": ("youtube",),
        "tiktok": ("tiktok",),
        "shopify": ("shopify",),
        "wordpress": ("wordpress",),
    }

    OPTIMIZATION_TERMS = (
        "optimize", "optimise", "improve", "grow", "boost", "increase",
        "strengthen", "enhance",
    )
    PROFILE_TERMS = ("profile", "presence", "account", "page", "personal brand")
    CONTENT_TERMS = (
        "content", "posts", "post", "publishing", "writing", "articles",
        "engagement",
    )
    ANALYTICS_TERMS = (
        "analytics", "performance", "insights", "metrics", "measure",
        "report",
    )
    SCHEDULING_TERMS = ("schedule", "scheduling", "calendar", "publish", "posting")

    def analyze(self, objective: str, *, reasoner=None) -> ObjectiveAnalysis:
        """Return capability requirements without executing any action."""

        if not isinstance(objective, str) or not objective.strip():
            raise ValueError("Objective must be a non-empty string.")

        text = objective.strip().lower()
        result = ObjectiveAnalysis(objective=objective.strip())

        for platform, terms in self.PLATFORM_RULES.items():
            if any(term in text for term in terms):
                result.platform = platform
                break

        if not result.platform:
            result.missing_context.append(
                "Target platform or application is not yet identified."
            )
            result.needs_clarification = True
            result.confidence = 0.2
            return self._apply_model_analysis(result, reasoner)


        optimizing = any(term in text for term in self.OPTIMIZATION_TERMS)
        profile_task = any(term in text for term in self.PROFILE_TERMS)
        content_task = any(term in text for term in self.CONTENT_TERMS)
        analytics_task = any(term in text for term in self.ANALYTICS_TERMS)
        scheduling_task = any(term in text for term in self.SCHEDULING_TERMS)

        if optimizing or profile_task:
            result.intent = "profile_or_presence_optimization"
            result.capabilities.append(
                ObjectiveCapability(
                    name=f"{result.platform}_profile_analysis",
                    purpose="Inspect the current profile and identify improvement opportunities.",
                    permission="external_read",
                    requires_user_approval=True,
                )
            )

        if optimizing:
            result.capabilities.append(
                ObjectiveCapability(
                    name="content_strategy",
                    purpose="Develop audience-relevant positioning and content recommendations.",
                    permission="read",
                )
            )

        if content_task or optimizing:
            result.intent = result.intent or "content_optimization"
            result.capabilities.append(
                ObjectiveCapability(
                    name=f"{result.platform}_content_optimization",
                    purpose="Evaluate and improve content for the target platform.",
                    permission="write",
                    requires_user_approval=True,
                )
            )

        if analytics_task or optimizing:
            result.capabilities.append(
                ObjectiveCapability(
                    name=f"{result.platform}_performance_analytics",
                    purpose="Measure platform performance and identify improvement opportunities.",
                    permission="external_read",
                    requires_user_approval=True,
                )
            )

        if scheduling_task:
            result.capabilities.append(
                ObjectiveCapability(
                    name=f"{result.platform}_content_scheduling",
                    purpose="Prepare and schedule approved content.",
                    permission="write",
                    requires_user_approval=True,
                )
            )

        if not result.capabilities:
            result.missing_context.append(
                "The requested outcome is not specific enough to identify the required platform functions."
            )
            result.needs_clarification = True
            result.confidence = 0.35
            return self._apply_model_analysis(result, reasoner)

        result.confidence = 0.8 if optimizing else 0.65
        return result

    @staticmethod
    def _apply_model_analysis(result: ObjectiveAnalysis, reasoner) -> ObjectiveAnalysis:
        """Use advisory model decomposition only when deterministic rules are insufficient."""

        analyze = getattr(reasoner, "analyze_objective", None)
        if not callable(analyze):
            return result

        try:
            proposed = analyze(result.objective)
        except Exception:
            return result

        if not getattr(proposed, "success", False):
            return result

        validated = []
        for item in getattr(proposed, "capabilities", []):
            name = getattr(item, "name", "")
            purpose = getattr(item, "purpose", "")
            permission = getattr(item, "permission", "read")
            if not isinstance(name, str) or not re.fullmatch(
                r"[a-z][a-z0-9_]{1,63}", name
            ):
                continue
            if not isinstance(purpose, str) or not purpose.strip():
                continue
            if permission not in {"read", "draft", "external_read", "external_write"}:
                continue
            validated.append(
                ObjectiveCapability(
                    name=name,
                    purpose=purpose.strip()[:500],
                    permission=permission,
                    requires_user_approval=permission in {
                        "external_read", "external_write"
                    },
                )
            )

        if not validated:
            return result

        result.platform = (
            getattr(proposed, "platform", "") or result.platform
        )[:80]
        result.intent = (
            getattr(proposed, "intent", "") or result.intent
        )[:120]
        existing = {item.name for item in result.capabilities}
        result.capabilities.extend(
            item for item in validated if item.name not in existing
        )
        result.missing_context = [
            item for item in getattr(proposed, "missing_context", [])
            if isinstance(item, str) and item.strip()
        ]
        result.needs_clarification = bool(result.missing_context)
        result.confidence = max(result.confidence, 0.6)
        return result


objective_capability_analyzer = ObjectiveCapabilityAnalyzer()
