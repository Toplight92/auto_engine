"""Specialized Digital Marketing QA planning for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class MarketingQACheck:
    """One structured QA check for a Digital Marketing project."""

    check_id: str
    name: str
    description: str
    required: bool = True


@dataclass
class MarketingQAPlan:
    """Structured QA plan for a Digital Marketing project."""

    project_context: str
    checks: List[MarketingQACheck] = field(default_factory=list)
    intent_checks: Dict[str, List[str]] = field(default_factory=dict)
    acceptance_criteria: List[str] = field(default_factory=list)
    revision_requirements: List[str] = field(default_factory=list)


class MarketingQAAgent:
    """Validate Digital Marketing strategy and campaign planning."""

    name = "digital_marketing_qa"

    def create_qa_plan(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        architecture: Any,
        specification: Any,
    ) -> MarketingQAPlan:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        project_context = getattr(
            request,
            "raw_request",
            "",
        ).strip()

        checks = [
            MarketingQACheck(
                "MKT-001",
                "Objective alignment",
                "Verify that the marketing strategy is tied to explicit business or marketing outcomes.",
            ),
            MarketingQACheck(
                "MKT-002",
                "Audience definition",
                "Verify that the target audience and relevant segments are clearly represented.",
            ),
            MarketingQACheck(
                "MKT-003",
                "Market and positioning fit",
                "Verify that market context, positioning, differentiation, and offer decisions fit the project.",
            ),
            MarketingQACheck(
                "MKT-004",
                "Messaging coherence",
                "Verify that messaging, value propositions, objections, proof points, and calls to action are coherent.",
            ),
            MarketingQACheck(
                "MKT-005",
                "Customer journey",
                "Verify that acquisition, customer journey, funnel, and conversion paths are logically connected.",
            ),
            MarketingQACheck(
                "MKT-006",
                "Channel fit",
                "Verify that selected channels are justified by the audience, objective, offer, resources, and evidence.",
            ),
            MarketingQACheck(
                "MKT-007",
                "Measurement",
                "Verify that tracking, attribution, KPIs, reporting, and measurement requirements are defined.",
            ),
            MarketingQACheck(
                "MKT-008",
                "Optimization",
                "Verify that experimentation, performance diagnosis, and optimization decisions are measurable and evidence-based.",
            ),
            MarketingQACheck(
                "MKT-009",
                "Project specificity",
                "Verify that the marketing solution is derived from this project's context rather than generic template reuse.",
            ),
            MarketingQACheck(
                "MKT-010",
                "Compliance and risk",
                "Verify that advertising, privacy, claims, platform, industry, and brand-safety constraints are addressed where applicable.",
            ),
            MarketingQACheck(
                "MKT-011",
                "Execution handoff",
                "Verify that the final marketing plan contains sufficient detail for authorized execution or handoff.",
            ),
        ]

        intent_checks: Dict[str, List[str]] = {}

        if "strategy" in intents:
            intent_checks["strategy"] = [
                "Integrated strategy covers objectives, audience, positioning, offer, channels, and measurement.",
                "Channel priorities are justified by project context and available evidence.",
            ]

        if "social_media" in intents:
            intent_checks["social_media"] = [
                "Social strategy identifies audience, platform role, content themes, engagement, and conversion paths.",
                "Publishing and engagement requirements are measurable.",
            ]

        if "content_marketing" in intents:
            intent_checks["content_marketing"] = [
                "Content themes and formats address defined audience needs and business outcomes.",
                "Distribution connects content activity to measurable acquisition, conversion, or retention outcomes.",
            ]

        if "email_marketing" in intents:
            intent_checks["email_marketing"] = [
                "Email segmentation and lifecycle stages are defined.",
                "Sequences, calls to action, timing, and measurement are coherent.",
            ]

        if "seo" in intents:
            intent_checks["seo"] = [
                "SEO decisions reflect search intent, audience needs, and competitive context.",
                "Organic visibility and search-performance measurement are defined.",
            ]

        if "paid_advertising" in intents:
            intent_checks["paid_advertising"] = [
                "Campaign objectives, audiences, budget boundaries, placements, and optimization goals are defined.",
                "Creative, landing-page, conversion, tracking, and measurement dependencies are represented.",
                "Platform execution remains compatible with the authorized platform selected during execution planning.",
            ]

        if "lead_generation" in intents:
            intent_checks["lead_generation"] = [
                "Lead sources, offers, capture mechanisms, and qualification criteria are defined.",
                "Lead nurture and lead-to-customer paths are measurable and coherent.",
            ]

        if "customer_acquisition" in intents:
            intent_checks["customer_acquisition"] = [
                "Acquisition path is defined from audience discovery through conversion.",
                "Acquisition performance and relevant channel economics can be measured.",
            ]

        if "conversion_optimization" in intents:
            intent_checks["conversion_optimization"] = [
                "Conversion points, friction, objections, and drop-offs are identified.",
                "Optimization hypotheses are testable and tied to measurable outcomes.",
            ]

        if "funnel" in intents:
            intent_checks["funnel"] = [
                "Funnel stages, entry points, decision points, conversion events, and recovery paths are defined.",
                "Messages, offers, channels, and measurements align with funnel stages.",
            ]

        if "retention" in intents:
            intent_checks["retention"] = [
                "Customer lifecycle stages and retention objectives are defined.",
                "Re-engagement, remarketing, loyalty, or repeat-value activities are measurable.",
            ]

        if "campaign_optimization" in intents:
            intent_checks["campaign_optimization"] = [
                "Campaign performance diagnosis uses defined KPIs and constraints.",
                "Optimization decisions have explicit evidence-based criteria.",
            ]

        if "marketing_analytics" in intents:
            intent_checks["marketing_analytics"] = [
                "Marketing performance questions and required dimensions are clearly defined.",
                "Analysis produces actionable insights rather than metrics without decisions.",
            ]

        acceptance_criteria = [
            "The marketing plan addresses the project's stated objective and business context.",
            "Audience, market, positioning, offer, messaging, and customer journey are coherent.",
            "Channels and campaigns are appropriate to the project context.",
            "Measurement, tracking, attribution, KPIs, and optimization requirements are testable.",
            "The solution is project-specific and does not rely on unjustified generic templates.",
            "Required compliance and risk considerations are represented.",
            "The output is sufficiently complete for review and authorized execution handoff.",
        ]

        revision_requirements = [
            "Revise any requirement that is missing, contradictory, unsupported, or insufficiently specific.",
            "Re-check affected strategy, funnel, channel, measurement, and optimization decisions after revision.",
            "Repeat relevant QA checks before final marketing handoff.",
        ]

        return MarketingQAPlan(
            project_context=project_context,
            checks=checks,
            intent_checks=intent_checks,
            acceptance_criteria=acceptance_criteria,
            revision_requirements=revision_requirements,
        )
