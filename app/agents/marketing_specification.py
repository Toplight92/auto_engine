"""Specialized Digital Marketing specification generation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class MarketingSpecification:
    """Structured specification for a Digital Marketing project."""

    project_context: str
    marketing_objectives: List[str] = field(default_factory=list)
    business_context: List[str] = field(default_factory=list)
    target_audience: List[str] = field(default_factory=list)
    market_context: List[str] = field(default_factory=list)
    positioning: List[str] = field(default_factory=list)
    offer: List[str] = field(default_factory=list)
    messaging: List[str] = field(default_factory=list)
    customer_journey: List[str] = field(default_factory=list)
    acquisition_channels: List[str] = field(default_factory=list)
    content_strategy: List[str] = field(default_factory=list)
    paid_advertising: List[str] = field(default_factory=list)
    lead_generation: List[str] = field(default_factory=list)
    funnel: List[str] = field(default_factory=list)
    conversion_optimization: List[str] = field(default_factory=list)
    retention: List[str] = field(default_factory=list)
    campaign_plan: List[str] = field(default_factory=list)
    budget_resources: List[str] = field(default_factory=list)
    tracking_attribution: List[str] = field(default_factory=list)
    kpis_measurement: List[str] = field(default_factory=list)
    analytics_insights: List[str] = field(default_factory=list)
    experimentation_optimization: List[str] = field(default_factory=list)
    platform_requirements: List[str] = field(default_factory=list)
    compliance_risk: List[str] = field(default_factory=list)
    originality_requirements: List[str] = field(default_factory=list)
    review_requirements: List[str] = field(default_factory=list)
    delivery_requirements: List[str] = field(default_factory=list)
    acceptance_criteria: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)


class MarketingSpecificationAgent:
    """Build a project-specific Digital Marketing specification."""

    name = "digital_marketing_specification"

    def generate(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        architecture: Any,
    ) -> MarketingSpecification:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        requirements = getattr(
            assessment,
            "domain_requirements",
            {},
        ).get(
            "digital_marketing",
            [],
        )

        project_context = getattr(
            request,
            "raw_request",
            "",
        ).strip()

        specification = MarketingSpecification(
            project_context=project_context,
            marketing_objectives=self._requirements(
                requirements,
                "marketing outcome",
            ),
            business_context=self._requirements(
                requirements,
                "business",
            ),
            target_audience=self._requirements(
                requirements,
                "target audience",
            ),
            market_context=self._requirements(
                requirements,
                "market",
            ),
            positioning=self._requirements(
                requirements,
                "positioned",
            ),
            offer=self._requirements(
                requirements,
                "offer",
            ),
            messaging=self._requirements(
                requirements,
                "messages",
            ),
            customer_journey=self._requirements(
                requirements,
                "customer journey",
            ),
            acquisition_channels=self._requirements(
                requirements,
                "acquisition channels",
            ),
            content_strategy=self._requirements(
                requirements,
                "content strategy",
            ),
            paid_advertising=self._requirements(
                requirements,
                "paid advertising",
            ),
            lead_generation=self._requirements(
                requirements,
                "lead generation",
            ),
            funnel=self._requirements(
                requirements,
                "funnel",
            ),
            conversion_optimization=self._requirements(
                requirements,
                "conversion",
            ),
            retention=self._requirements(
                requirements,
                "retention",
            ),
            campaign_plan=self._requirements(
                requirements,
                "campaign",
            ),
            budget_resources=self._requirements(
                requirements,
                "budget",
            ),
            tracking_attribution=self._requirements(
                requirements,
                "attribution",
            ),
            kpis_measurement=self._requirements(
                requirements,
                "kpi",
            ),
            analytics_insights=self._requirements(
                requirements,
                "analytics",
            ),
            experimentation_optimization=self._requirements(
                requirements,
                "experimentation",
            ),
            platform_requirements=self._requirements(
                requirements,
                "platform",
            ),
            compliance_risk=self._requirements(
                requirements,
                "compliance",
            ),
            originality_requirements=[
                "Base marketing decisions on this project's business, audience, market, offer, and objectives.",
                "Do not reuse unrelated campaign strategies or generic marketing templates without contextual justification.",
                "Prefer deliberate channel, messaging, funnel, and optimization decisions supported by the project requirements and available evidence.",
            ],
            review_requirements=self._requirements(
                requirements,
                "review",
            ),
            delivery_requirements=self._requirements(
                requirements,
                "delivery",
            ),
            acceptance_criteria=[
                "Marketing objectives and intended business outcomes are clearly represented.",
                "Target audience, market context, positioning, offer, and messaging requirements are addressed.",
                "Acquisition channels, customer journey, funnel, and campaign requirements are addressed where applicable.",
                "Measurement, KPIs, tracking, attribution, and optimization requirements are defined.",
                "Marketing decisions are specific to the project rather than generic template reuse.",
                "The specification is complete enough for strategy development and execution handoff.",
            ],
        )

        self._apply_intents(specification, intents)

        return specification

    @staticmethod
    def _requirements(
        requirements: List[str],
        keyword: str,
    ) -> List[str]:
        keyword = keyword.lower()
        return [
            requirement
            for requirement in requirements
            if keyword in requirement.lower()
        ]

    @staticmethod
    def _apply_intents(
        specification: MarketingSpecification,
        intents: set[str],
    ) -> None:
        if "strategy" in intents:
            specification.intent_outputs["strategy"] = [
                "Integrated marketing strategy",
                "Business and marketing objective alignment",
                "Channel-prioritization logic",
                "Strategic measurement framework",
            ]

        if "social_media" in intents:
            specification.content_strategy.extend([
                "Define social-media content themes and audience engagement requirements.",
                "Define platform-appropriate publishing and conversion paths.",
            ])
            specification.intent_outputs["social_media"] = [
                "Social-media strategy",
                "Content themes",
                "Publishing approach",
                "Engagement and conversion path",
            ]

        if "content_marketing" in intents:
            specification.content_strategy.extend([
                "Define content themes, formats, audience stages, and distribution requirements.",
                "Connect content activity to acquisition, education, conversion, and retention objectives.",
            ])
            specification.intent_outputs["content_marketing"] = [
                "Content strategy",
                "Content themes and formats",
                "Distribution plan",
                "Content-to-business-outcome mapping",
            ]

        if "email_marketing" in intents:
            specification.intent_outputs["email_marketing"] = [
                "Email audience segmentation",
                "Campaign and lifecycle sequences",
                "Email messaging and calls to action",
                "Email performance measurement",
            ]

        if "seo" in intents:
            specification.intent_outputs["seo"] = [
                "Search-demand and intent strategy",
                "Organic acquisition priorities",
                "Search-aligned content requirements",
                "SEO measurement framework",
            ]

        if "paid_advertising" in intents:
            specification.paid_advertising.extend([
                "Define campaign objectives, audiences, budget boundaries, placements, and optimization goals.",
                "Define required creative, landing-page, conversion, and tracking dependencies.",
                "Keep advertising-platform execution requirements compatible with the authorized platform selected later.",
            ])
            specification.intent_outputs["paid_advertising"] = [
                "Paid-media campaign structure",
                "Audience and budget requirements",
                "Creative and landing-page dependencies",
                "Tracking and optimization requirements",
            ]

        if "lead_generation" in intents:
            specification.lead_generation.extend([
                "Define lead sources, lead magnets or offers, capture mechanisms, and qualification criteria.",
                "Define the lead nurture and lead-to-customer path.",
            ])
            specification.intent_outputs["lead_generation"] = [
                "Lead sources",
                "Lead-capture requirements",
                "Qualification criteria",
                "Nurture and conversion path",
            ]

        if "customer_acquisition" in intents:
            specification.intent_outputs["customer_acquisition"] = [
                "Acquisition journey",
                "Channel strategy",
                "Acquisition measurement",
                "Customer-conversion requirements",
            ]

        if "conversion_optimization" in intents:
            specification.conversion_optimization.extend([
                "Identify conversion points, friction, objections, and measurable drop-off areas.",
                "Define testable optimization hypotheses and evaluation requirements.",
            ])
            specification.intent_outputs["conversion_optimization"] = [
                "Conversion-point analysis",
                "Friction and objection analysis",
                "Optimization hypotheses",
                "Experiment and measurement requirements",
            ]

        if "funnel" in intents:
            specification.funnel.extend([
                "Define funnel stages, entry points, decision points, conversion events, and recovery paths.",
                "Map audience state, message, offer, channel, and measurement requirements across funnel stages.",
            ])
            specification.intent_outputs["funnel"] = [
                "Funnel stages",
                "Conversion events",
                "Nurture and recovery paths",
                "Stage-level measurement",
            ]

        if "retention" in intents:
            specification.retention.extend([
                "Define customer lifecycle stages and retention objectives.",
                "Define relevant re-engagement, remarketing, loyalty, or repeat-value activities.",
            ])
            specification.intent_outputs["retention"] = [
                "Lifecycle stages",
                "Retention strategy",
                "Re-engagement requirements",
                "Repeat-value measurement",
            ]

        if "campaign_optimization" in intents:
            specification.experimentation_optimization.extend([
                "Define campaign performance diagnosis and optimization decision requirements.",
                "Define evidence-based criteria for scaling, changing, pausing, or revising campaign elements.",
            ])
            specification.intent_outputs["campaign_optimization"] = [
                "Campaign performance diagnosis",
                "Optimization decisions",
                "Scaling and revision criteria",
            ]

        if "marketing_analytics" in intents:
            specification.analytics_insights.extend([
                "Define the marketing performance questions that analysis must answer.",
                "Identify required dimensions, trends, anomalies, and actionable performance insights.",
            ])
            specification.intent_outputs["marketing_analytics"] = [
                "Marketing performance analysis",
                "Measurement dimensions",
                "Performance insights",
                "Decision-support outputs",
            ]

        if "general_digital_marketing" in intents or not intents:
            specification.intent_outputs["general_digital_marketing"] = [
                "Determine the appropriate marketing scope from the project context.",
                "Define the required strategy, campaign, measurement, and execution-handoff outputs.",
            ]
