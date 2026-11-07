"""Specialized Digital Marketing documentation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class MarketingDocumentationPackage:
    """Structured documentation package for a Digital Marketing project."""

    project_context: str
    executive_summary: List[str] = field(default_factory=list)
    strategy_summary: List[str] = field(default_factory=list)
    audience_and_positioning: List[str] = field(default_factory=list)
    channel_plan: List[str] = field(default_factory=list)
    campaign_plan: List[str] = field(default_factory=list)
    funnel_and_customer_journey: List[str] = field(default_factory=list)
    content_and_messaging: List[str] = field(default_factory=list)
    measurement_and_analytics: List[str] = field(default_factory=list)
    optimization_plan: List[str] = field(default_factory=list)
    compliance_and_risk: List[str] = field(default_factory=list)
    qa_summary: List[str] = field(default_factory=list)
    intent_outputs: Dict[str, List[str]] = field(default_factory=dict)
    handoff_notes: List[str] = field(default_factory=list)
    revision_notes: List[str] = field(default_factory=list)


class MarketingDocumentationAgent:
    """Generate project-specific Digital Marketing documentation."""

    name = "digital_marketing_documentation"

    def generate(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        architecture: Any,
        specification: Any,
        qa_plan: Any,
    ) -> MarketingDocumentationPackage:
        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        project_context = getattr(
            request,
            "raw_request",
            "",
        ).strip()

        package = MarketingDocumentationPackage(
            project_context=project_context,
            executive_summary=[
                "Document the project's marketing objective, business context, audience, and intended outcome.",
                "Summarize the project-specific strategy and the reasoning behind its major marketing decisions.",
            ],
            strategy_summary=[
                "Document positioning, offer, messaging, customer journey, acquisition approach, and campaign direction.",
                "Record the relationship between business objectives, audience needs, channels, campaigns, and measurable outcomes.",
            ],
            audience_and_positioning=[
                "Document target audiences, relevant segments, market context, positioning, differentiation, and offer requirements.",
            ],
            channel_plan=[
                "Document selected acquisition channels and the role each channel plays in the project.",
                "Record channel dependencies, assumptions, constraints, and measurement requirements.",
            ],
            campaign_plan=[
                "Document campaign phases, audiences, assets, dependencies, timelines, and milestones where applicable.",
            ],
            funnel_and_customer_journey=[
                "Document customer journey stages, funnel entry points, decision points, conversion events, nurture paths, and recovery paths.",
            ],
            content_and_messaging=[
                "Document messaging, value propositions, content themes, formats, calls to action, and distribution requirements.",
            ],
            measurement_and_analytics=[
                "Document tracking, attribution, KPIs, reporting dimensions, measurement periods, and required analytics.",
            ],
            optimization_plan=[
                "Document experiments, hypotheses, performance diagnosis, optimization decisions, and evidence-based revision criteria.",
            ],
            compliance_and_risk=[
                "Document relevant advertising policies, privacy requirements, claims, industry restrictions, and brand-safety considerations.",
            ],
            qa_summary=[
                check.description
                for check in getattr(qa_plan, "checks", [])
            ],
            handoff_notes=[
                "Provide sufficient strategic and operational detail for authorized execution or implementation handoff.",
                "Keep platform-specific execution details dependent on the authorized integrations selected later.",
                "Clearly identify assumptions, unresolved requirements, dependencies, and required approvals.",
            ],
            revision_notes=[
                "Record requested revisions and the affected strategy or campaign areas.",
                "Re-run relevant QA checks after substantive revisions before final handoff.",
            ],
        )

        self._apply_intents(package, intents, specification)

        return package

    @staticmethod
    def _apply_intents(
        package: MarketingDocumentationPackage,
        intents: set[str],
        specification: Any,
    ) -> None:
        if "strategy" in intents:
            package.intent_outputs["strategy"] = [
                "Integrated marketing strategy summary",
                "Strategic objectives and priorities",
                "Channel-prioritization rationale",
                "Measurement framework",
            ]

        if "social_media" in intents:
            package.intent_outputs["social_media"] = [
                "Social-media strategy",
                "Content and publishing structure",
                "Audience engagement approach",
                "Social conversion measurement",
            ]

        if "content_marketing" in intents:
            package.intent_outputs["content_marketing"] = [
                "Content strategy",
                "Content themes and formats",
                "Distribution plan",
                "Content performance measurement",
            ]

        if "email_marketing" in intents:
            package.intent_outputs["email_marketing"] = [
                "Email audience segmentation",
                "Campaign and lifecycle sequences",
                "Email messaging and calls to action",
                "Email performance measurement",
            ]

        if "seo" in intents:
            package.intent_outputs["seo"] = [
                "SEO strategy",
                "Search-intent priorities",
                "Organic content/site priorities",
                "SEO measurement framework",
            ]

        if "paid_advertising" in intents:
            package.campaign_plan.extend([
                "Document paid-media objectives, audiences, budget boundaries, placements, creative dependencies, and optimization requirements.",
            ])
            package.intent_outputs["paid_advertising"] = [
                "Paid-media campaign plan",
                "Audience and budget requirements",
                "Creative and landing-page dependencies",
                "Tracking and optimization requirements",
            ]

        if "lead_generation" in intents:
            package.funnel_and_customer_journey.extend([
                "Document lead sources, lead capture, qualification, nurture, and lead-to-customer transition requirements.",
            ])
            package.intent_outputs["lead_generation"] = [
                "Lead-generation plan",
                "Lead-capture structure",
                "Qualification requirements",
                "Nurture and conversion path",
            ]

        if "customer_acquisition" in intents:
            package.intent_outputs["customer_acquisition"] = [
                "Customer-acquisition journey",
                "Acquisition-channel plan",
                "Acquisition measurement",
                "Conversion requirements",
            ]

        if "conversion_optimization" in intents:
            package.optimization_plan.extend([
                "Document conversion friction, objections, drop-offs, optimization hypotheses, experiments, and measurement criteria.",
            ])
            package.intent_outputs["conversion_optimization"] = [
                "Conversion diagnosis",
                "Optimization hypotheses",
                "Experiment plan",
                "Conversion measurement",
            ]

        if "funnel" in intents:
            package.intent_outputs["funnel"] = [
                "Funnel architecture",
                "Stage transitions",
                "Nurture and recovery paths",
                "Funnel-stage measurement",
            ]

        if "retention" in intents:
            package.intent_outputs["retention"] = [
                "Customer lifecycle plan",
                "Retention activities",
                "Re-engagement approach",
                "Repeat-value measurement",
            ]

        if "campaign_optimization" in intents:
            package.intent_outputs["campaign_optimization"] = [
                "Campaign performance diagnosis",
                "Optimization decisions",
                "Scaling and revision criteria",
            ]

        if "marketing_analytics" in intents:
            package.measurement_and_analytics.extend([
                "Document marketing performance questions, required analysis dimensions, trends, anomalies, and actionable insights.",
            ])
            package.intent_outputs["marketing_analytics"] = [
                "Marketing performance analysis",
                "Measurement dimensions",
                "Performance insights",
                "Decision-support outputs",
            ]

        if "general_digital_marketing" in intents or not intents:
            package.intent_outputs["general_digital_marketing"] = [
                "Project-specific marketing documentation",
                "Strategy and campaign summary",
                "Measurement and optimization summary",
                "Execution-handoff documentation",
            ]
