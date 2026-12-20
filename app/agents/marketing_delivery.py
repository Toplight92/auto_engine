"""Specialized Digital Marketing delivery preparation for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class MarketingDeliveryPackage:
    """Structured delivery package for a Digital Marketing project."""

    project_context: str
    status: str = "ready_for_marketing_handoff"
    strategy_deliverables: List[str] = field(default_factory=list)
    campaign_deliverables: List[str] = field(default_factory=list)
    audience_deliverables: List[str] = field(default_factory=list)
    funnel_deliverables: List[str] = field(default_factory=list)
    content_deliverables: List[str] = field(default_factory=list)
    measurement_deliverables: List[str] = field(default_factory=list)
    optimization_deliverables: List[str] = field(default_factory=list)
    compliance_deliverables: List[str] = field(default_factory=list)
    intent_deliverables: Dict[str, List[str]] = field(default_factory=dict)
    approvals_required: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    unresolved_items: List[str] = field(default_factory=list)
    delivery_notes: List[str] = field(default_factory=list)
    completed_artifacts: List[str] = field(default_factory=list)
    exported_files: List[str] = field(default_factory=list)
    export_manifest: str | None = None


class MarketingDeliveryAgent:
    """Prepare project-specific Digital Marketing handoff materials."""

    name = "digital_marketing_delivery"

    def prepare(
        self,
        request: Any,
        classification: Any,
        assessment: Any,
        architecture: Any,
        specification: Any,
        documentation: Any,
        qa_plan: Any,
    ) -> MarketingDeliveryPackage:
        project_context = getattr(
            request,
            "raw_request",
            "",
        ).strip()

        intents = set(
            getattr(classification, "design_intents", []) or []
        )

        package = MarketingDeliveryPackage(
            project_context=project_context,
            strategy_deliverables=[
                "Final marketing strategy and project-specific strategic direction",
                "Positioning, offer, messaging, and customer-journey decisions",
            ],
            campaign_deliverables=[
                "Campaign structure, phases, audiences, assets, dependencies, and milestones where applicable",
            ],
            audience_deliverables=[
                "Target-audience definition, segmentation, market context, and relevant customer needs",
            ],
            funnel_deliverables=[
                "Customer journey, funnel stages, conversion events, nurture paths, and recovery paths where applicable",
            ],
            content_deliverables=[
                "Content themes, formats, messaging, calls to action, and channel-specific content requirements",
            ],
            measurement_deliverables=[
                "Tracking, attribution, KPIs, reporting requirements, and measurement framework",
            ],
            optimization_deliverables=[
                "Experiments, hypotheses, optimization criteria, and evidence-based revision requirements",
            ],
            compliance_deliverables=[
                "Applicable advertising, privacy, claims, industry, and brand-safety requirements",
            ],
            approvals_required=[
                "Client or authorized stakeholder approval of strategy and campaign direction",
                "Approval of budget, offer, messaging, audiences, and material claims where applicable",
                "Authorization before any external platform execution or spend",
            ],
            assumptions=[
                "External advertising and marketing platforms remain controlled execution surfaces.",
                "Platform-specific actions require the appropriate authorized integration and permissions.",
                "Auto Engine does not treat planning approval as authorization for external execution.",
            ],
            delivery_notes=[
                "Deliver strategy and execution-handoff materials without claiming external campaign execution.",
                "Preserve project-specific decisions, assumptions, dependencies, and unresolved requirements.",
                "Re-run relevant QA after substantive revisions before final handoff.",
            ],
        )

        package.completed_artifacts = [
            name
            for name, value in {
                "request": request,
                "requirements": assessment,
                "classification": classification,
                "architecture": architecture,
                "marketing_specification": specification,
                "marketing_qa": qa_plan,
                "marketing_documentation": documentation,
            }.items()
            if value is not None
        ]

        package.unresolved_items.extend(
            getattr(assessment, "missing_information", []) or []
        )

        self._apply_intents(package, intents)

        return package

    @staticmethod
    def _apply_intents(
        package: MarketingDeliveryPackage,
        intents: set[str],
    ) -> None:
        if "strategy" in intents:
            package.intent_deliverables["strategy"] = [
                "Final strategic objectives",
                "Positioning and offer direction",
                "Channel strategy",
                "Measurement framework",
            ]

        if "social_media" in intents:
            package.intent_deliverables["social_media"] = [
                "Social-media strategy",
                "Content and publishing plan",
                "Audience engagement approach",
                "Social performance measurement",
            ]

        if "content_marketing" in intents:
            package.intent_deliverables["content_marketing"] = [
                "Content strategy",
                "Content themes and formats",
                "Distribution requirements",
                "Content measurement",
            ]

        if "email_marketing" in intents:
            package.intent_deliverables["email_marketing"] = [
                "Email segmentation",
                "Campaign and lifecycle sequences",
                "Email messaging",
                "Email measurement",
            ]

        if "seo" in intents:
            package.intent_deliverables["seo"] = [
                "SEO strategy",
                "Search-intent priorities",
                "Organic content and site priorities",
                "SEO measurement",
            ]

        if "paid_advertising" in intents:
            package.campaign_deliverables.append(
                "Paid-media objectives, audience requirements, budget boundaries, creative dependencies, tracking, and optimization requirements"
            )
            package.intent_deliverables["paid_advertising"] = [
                "Paid-media campaign handoff",
                "Audience and budget requirements",
                "Creative and landing-page dependencies",
                "Tracking and optimization requirements",
            ]

        if "lead_generation" in intents:
            package.funnel_deliverables.append(
                "Lead-source, lead-capture, qualification, nurture, and lead-to-customer requirements"
            )
            package.intent_deliverables["lead_generation"] = [
                "Lead-generation handoff",
                "Lead-capture requirements",
                "Qualification requirements",
                "Nurture and conversion path",
            ]

        if "customer_acquisition" in intents:
            package.intent_deliverables["customer_acquisition"] = [
                "Acquisition journey",
                "Acquisition-channel plan",
                "Acquisition measurement",
                "Conversion requirements",
            ]

        if "conversion_optimization" in intents:
            package.optimization_deliverables.append(
                "Conversion-friction analysis, optimization hypotheses, experiments, and measurement criteria"
            )
            package.intent_deliverables["conversion_optimization"] = [
                "Conversion diagnosis",
                "Optimization hypotheses",
                "Experiment plan",
                "Conversion measurement",
            ]

        if "funnel" in intents:
            package.intent_deliverables["funnel"] = [
                "Funnel architecture",
                "Stage transitions",
                "Nurture and recovery paths",
                "Funnel measurement",
            ]

        if "retention" in intents:
            package.intent_deliverables["retention"] = [
                "Customer lifecycle plan",
                "Retention activities",
                "Re-engagement approach",
                "Repeat-value measurement",
            ]

        if "campaign_optimization" in intents:
            package.intent_deliverables["campaign_optimization"] = [
                "Campaign performance diagnosis",
                "Optimization decisions",
                "Scaling and revision criteria",
            ]

        if "marketing_analytics" in intents:
            package.measurement_deliverables.append(
                "Marketing performance questions, analysis dimensions, trends, anomalies, and actionable insights"
            )
            package.intent_deliverables["marketing_analytics"] = [
                "Marketing performance analysis",
                "Measurement dimensions",
                "Performance insights",
                "Decision-support outputs",
            ]

        if "general_digital_marketing" in intents or not intents:
            package.intent_deliverables["general_digital_marketing"] = [
                "Project-specific marketing handoff",
                "Strategy and campaign summary",
                "Measurement and optimization materials",
                "Execution-handoff documentation",
            ]


if __name__ == "__main__":
    print("MarketingDeliveryAgent module loaded.")
