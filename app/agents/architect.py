"""Architecture design agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.agents.classifier import ProjectClassification
from app.agents.requirements import RequirementsAssessment
from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state


@dataclass
class ArchitecturePlan:
    """Structured technical architecture for an automation project."""

    project_summary: str
    components: List[str] = field(default_factory=list)
    workflow_steps: List[str] = field(default_factory=list)
    data_flow: List[str] = field(default_factory=list)
    integrations: List[str] = field(default_factory=list)
    human_approval_points: List[str] = field(default_factory=list)
    security_considerations: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)


class ArchitectAgent:
    """Design a preliminary architecture from project classification."""

    name = "architect"

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    def design(
        self,
        request: ClientRequest,
        classification: ProjectClassification,
        requirements: Optional[RequirementsAssessment] = None,
    ) -> ArchitecturePlan:
        """Create a preliminary architecture plan."""

        components: List[str] = []
        workflow_steps: List[str] = []
        data_flow: List[str] = []
        integrations: List[str] = []
        human_approval_points: List[str] = []
        security_considerations: List[str] = []
        assumptions: List[str] = []

        categories = set(classification.categories)
        design_intents = set(classification.design_intents)

        # ---------------------------------------------------------------
        # Digital Marketing specialization
        # ---------------------------------------------------------------
        if "digital_marketing" in categories:
            components.extend([
                "Marketing objective and business-outcome planning layer",
                "Target-audience and market-segmentation layer",
                "Market, competitor, and customer-context analysis layer",
                "Positioning, value-proposition, and offer strategy layer",
                "Marketing messaging and call-to-action planning layer",
                "Customer-journey and acquisition-channel planning layer",
                "Content and campaign strategy layer",
                "Marketing funnel and conversion-planning layer",
                "Lead-generation and customer-acquisition planning layer",
                "Retention, remarketing, and lifecycle-marketing layer",
                "Campaign measurement, attribution, and KPI layer",
                "Marketing experimentation and optimization layer",
                "Marketing review, QA, and revision layer",
            ])

            workflow_steps.extend([
                "Analyze the business objective, product or service, market context, and required marketing outcome",
                "Define the target audience, relevant segments, customer needs, and decision factors",
                "Analyze relevant market conditions, competitors, alternatives, and customer behavior",
                "Define positioning, differentiation, value proposition, offer structure, and key messaging",
                "Map the customer journey, acquisition paths, conversion events, and relevant lifecycle stages",
                "Select and prioritize acquisition channels according to the audience, objective, offer, resources, and evidence",
                "Develop the required content, campaign structure, creative direction, and channel-specific messaging",
                "Design the marketing funnel, lead-generation path, nurture sequence, and conversion points where required",
                "Define retention, remarketing, re-engagement, or lifecycle activities where relevant",
                "Define campaign budgets, resources, timelines, dependencies, and implementation constraints",
                "Define tracking, attribution, KPIs, reporting requirements, and measurement methodology",
                "Identify experiments, hypotheses, optimization opportunities, and decision rules for iterative improvement",
                "Review the marketing architecture for strategic coherence, measurable outcomes, project fit, and requirements coverage",
                "Apply requested marketing-strategy revisions",
            ])

            data_flow.extend([
                "Business objective → audience and market context → marketing strategy",
                "Audience and market context → positioning, offer, and messaging",
                "Positioning and offer → acquisition channels → content and campaign structure",
                "Campaign structure → customer journey and funnel → lead/conversion paths",
                "Campaign activity → tracking and attribution → KPI measurement and reporting",
                "Performance evidence → experiments and optimization decisions → revised marketing strategy",
                "Marketing strategy → review/QA → approval → execution handoff",
            ])

        # ---------------------------------------------------------------
        # Digital Marketing intent-specific planning
        # ---------------------------------------------------------------
        if "digital_marketing" in categories:
            if "strategy" in design_intents:
                components.extend([
                    "Integrated marketing-strategy planning layer",
                    "Channel-prioritization and strategic-decision layer",
                ])
                workflow_steps.extend([
                    "Build an integrated marketing strategy around the defined business objective, audience, positioning, offer, channels, and measurement model",
                    "Prioritize marketing activities according to expected business relevance, available resources, and supporting evidence",
                ])
                data_flow.append(
                    "Business objective → integrated marketing strategy → prioritized channel and campaign plan"
                )

            if "social_media" in design_intents:
                components.extend([
                    "Social-media channel and audience strategy layer",
                    "Social-content and publishing-plan layer",
                ])
                workflow_steps.extend([
                    "Define the role of social media within the broader acquisition, engagement, and conversion strategy",
                    "Develop platform-appropriate content themes, publishing structure, audience engagement, and conversion paths",
                ])
                data_flow.append(
                    "Audience and objective → social strategy → content/publishing plan → engagement/conversion measurement"
                )

            if "content_marketing" in design_intents:
                components.extend([
                    "Content strategy and topic-planning layer",
                    "Content-distribution and lifecycle layer",
                ])
                workflow_steps.extend([
                    "Define content themes, audience needs, content stages, formats, distribution channels, and desired business outcomes",
                    "Connect content activity to acquisition, education, trust-building, conversion, and retention objectives",
                ])
                data_flow.append(
                    "Audience needs → content strategy → content distribution → engagement/conversion outcomes"
                )

            if "email_marketing" in design_intents:
                components.extend([
                    "Email audience-segmentation and lifecycle layer",
                    "Email campaign and automation-planning layer",
                ])
                workflow_steps.extend([
                    "Define email audience segments, lifecycle stages, campaign objectives, and relevant message sequences",
                    "Plan email content, calls to action, timing, measurement, and lifecycle transitions",
                ])
                data_flow.append(
                    "Audience/lifecycle state → email campaign or sequence → engagement/conversion measurement"
                )

            if "seo" in design_intents:
                components.extend([
                    "Search-demand and SEO strategy layer",
                    "Organic visibility and content-alignment layer",
                ])
                workflow_steps.extend([
                    "Analyze search intent, audience needs, relevant search opportunities, and competitive search context",
                    "Align content and website requirements with organic acquisition objectives and measurable search outcomes",
                ])
                data_flow.append(
                    "Search demand and intent → SEO strategy → content/site priorities → organic performance measurement"
                )

            if "paid_advertising" in design_intents:
                components.extend([
                    "Paid-media campaign strategy layer",
                    "Paid-audience, budget, and optimization layer",
                    "Advertising-platform execution handoff layer",
                ])
                workflow_steps.extend([
                    "Define paid-media objectives, audiences, campaign structure, budget boundaries, placements, and optimization goals",
                    "Map required creative, landing-page, tracking, and conversion dependencies",
                    "Prepare platform-agnostic execution specifications for the authorized advertising platform",
                ])
                data_flow.append(
                    "Paid-media objective → audience/budget/campaign structure → platform execution specification → performance measurement"
                )

            if "lead_generation" in design_intents:
                components.extend([
                    "Lead-source and qualification planning layer",
                    "Lead-capture and nurture-path layer",
                ])
                workflow_steps.extend([
                    "Define lead sources, lead magnets or offers, capture mechanisms, qualification criteria, and follow-up requirements",
                    "Connect lead generation to nurture, qualification, conversion, and measurement processes",
                ])
                data_flow.append(
                    "Acquisition source → lead capture → qualification/nurture → sales or conversion outcome"
                )

            if "customer_acquisition" in design_intents:
                components.extend([
                    "Customer-acquisition strategy layer",
                    "Acquisition-channel economics and measurement layer",
                ])
                workflow_steps.extend([
                    "Define the acquisition path from audience discovery through conversion and identify the primary acquisition constraints",
                    "Establish channel-level measurement requirements and acquisition performance criteria",
                ])
                data_flow.append(
                    "Target audience → acquisition channels → conversion path → acquisition performance measurement"
                )

            if "conversion_optimization" in design_intents:
                components.extend([
                    "Conversion-funnel diagnosis layer",
                    "Conversion experiment and remediation layer",
                ])
                workflow_steps.extend([
                    "Identify conversion points, friction, objections, drop-offs, and evidence affecting conversion performance",
                    "Develop testable hypotheses and prioritize conversion improvements according to expected impact and available evidence",
                ])
                data_flow.append(
                    "Funnel evidence → friction diagnosis → optimization hypothesis → experiment → conversion measurement"
                )

            if "funnel" in design_intents:
                components.extend([
                    "Marketing-funnel architecture layer",
                    "Funnel-stage transition and nurture layer",
                ])
                workflow_steps.extend([
                    "Define funnel stages, entry points, decision points, conversion events, nurture paths, and recovery paths",
                    "Connect each funnel stage to its audience state, message, offer, channel, and measurement requirements",
                ])
                data_flow.append(
                    "Audience entry → funnel stages → nurture/decision points → conversion event → lifecycle transition"
                )

            if "retention" in design_intents:
                components.extend([
                    "Customer-lifecycle and retention strategy layer",
                    "Remarketing and re-engagement planning layer",
                ])
                workflow_steps.extend([
                    "Define relevant customer lifecycle stages, retention objectives, re-engagement opportunities, and repeat-value paths",
                    "Develop retention or remarketing activities based on customer behavior, lifecycle state, and measurable outcomes",
                ])
                data_flow.append(
                    "Customer lifecycle state → retention/re-engagement activity → repeat engagement or value measurement"
                )

            if "campaign_optimization" in design_intents:
                components.extend([
                    "Campaign performance-diagnosis layer",
                    "Campaign optimization decision layer",
                ])
                workflow_steps.extend([
                    "Analyze campaign performance against objectives, KPIs, budget constraints, and relevant benchmarks",
                    "Identify underperforming or scalable campaign elements and define evidence-based optimization actions",
                ])
                data_flow.append(
                    "Campaign data → performance diagnosis → optimization decision → revised campaign → KPI measurement"
                )

            if "marketing_analytics" in design_intents:
                components.extend([
                    "Marketing analytics and reporting layer",
                    "Performance-insight and decision-support layer",
                ])
                workflow_steps.extend([
                    "Define the marketing metrics, reporting dimensions, attribution requirements, and performance questions that must be answered",
                    "Analyze available marketing evidence to identify trends, anomalies, opportunities, and actionable performance insights",
                ])
                data_flow.append(
                    "Marketing data → measurement/attribution → performance analysis → actionable marketing insight"
                )

            if "general_digital_marketing" in design_intents:
                components.append(
                    "General digital-marketing strategy and deliverable planning layer"
                )
                workflow_steps.append(
                    "Determine the appropriate digital-marketing strategy, channels, campaigns, measurement, and deliverables from the project's specific context"
                )
                data_flow.append(
                    "Marketing request → project-specific strategy scope → campaign/measurement plan"
                )

        automation_categories = {
            "crm_automation",
            "database",
            "api_integration",
            "webhook",
            "chatbot",
            "ai_agent",
            "document_automation",
            "workflow_automation",
        }

        if categories.intersection(automation_categories):
            components.append("Client-facing input or event source")
            components.append("Automation workflow engine")

        if "crm_automation" in categories:
            components.append("CRM / customer record management")
            integrations.append("CRM platform")

        if "database" in categories:
            components.append("Structured project database")
            integrations.append("Database system")

        if "api_integration" in categories:
            components.append("API integration layer")
            integrations.append("External API")

        if "webhook" in categories:
            components.append("Webhook event receiver")
            integrations.append("Webhook endpoint")

        if "chatbot" in categories:
            components.append("AI chatbot / conversational interface")

        if "ai_agent" in categories:
            components.append("AI agent decision layer")

        if "document_automation" in categories:
            components.append("Document processing layer")

        if "prompt_engineering" in categories:
            components.append("Prompt management and evaluation layer")

        # ---------------------------------------------------------------
        # Design / creative automation capabilities
        # ---------------------------------------------------------------
        if "graphic_design" in categories:
            components.extend([
                "Graphic-design brief and creative-direction layer",
                "Project-specific creative concept and originality layer",
                "Graphic layout and composition specification layer",
                "Typography, color, imagery, and brand-identity layer",
                "Channel-specific format and dimension specification layer",
                "Anti-template and design-distinctiveness validation layer",
                "Graphic-design review, QA, and revision layer",
            ])

            workflow_steps.extend([
                "Analyze the design purpose, target audience, message, and required call to action",
                "Develop a project-specific creative concept based on the client's identity, purpose, and content",
                "Deliberately avoid reusing generic templates, repeated compositions, or visual treatments from unrelated projects",
                "Define the visual concept, composition, hierarchy, and layout",
                "Specify typography, colors, imagery, branding, and visual style",
                "For logo work, develop a simple, memorable, brand-specific concept without unnecessary visual complexity",
                "Define required dimensions, resolution, orientation, and platform-specific formats",
                "Prepare the graphic-design deliverable and required export specifications",
                "Review the design for originality, visual quality, brand consistency, readability, simplicity, and requirements coverage",
                "Check that the final design does not unnecessarily resemble a previous project or generic AI-style template",
                "Apply requested graphic-design revisions",
            ])

            data_flow.extend([
                "Design brief → project-specific creative direction and visual concept",
                "Creative direction → original layout, composition, typography, imagery, and branding specification",
                "Brand identity → simple and memorable logo concept when logo design is requested",
                "Design specification → channel-specific format and export requirements",
                "Graphic design output → distinctiveness/anti-template QA → review → revision cycle",
            ])

        # ---------------------------------------------------------------
        # Graphic Design intent-specific planning
        # ---------------------------------------------------------------
        if "graphic_design" in categories:
            if "flyer" in design_intents:
                components.extend([
                    "Flyer-specific hierarchy and call-to-action planning layer",
                    "Flyer composition and message-priority layer",
                ])
                workflow_steps.extend([
                    "Define flyer headline, supporting message, offer, and call-to-action hierarchy",
                    "Plan the flyer composition around the intended audience, purpose, and usage channel",
                ])
                data_flow.extend([
                    "Flyer brief → message hierarchy and CTA → flyer composition specification",
                ])

            if "poster" in design_intents:
                components.extend([
                    "Poster focal-point and readability planning layer",
                    "Poster announcement/event hierarchy layer",
                ])
                workflow_steps.extend([
                    "Define the primary focal point and information hierarchy for fast visual comprehension",
                    "Plan poster typography and composition for clear announcement or event communication",
                ])
                data_flow.extend([
                    "Poster brief → focal hierarchy and readability requirements → poster composition",
                ])

            if "banner" in design_intents:
                components.extend([
                    "Banner wide-format composition layer",
                    "Distance-readability and visibility planning layer",
                ])
                workflow_steps.extend([
                    "Define wide-format composition and dominant visual/message areas",
                    "Check readability and visibility at the intended viewing distance",
                ])
                data_flow.extend([
                    "Banner brief → wide-format hierarchy → visibility/readability specification",
                ])

            if "brochure" in design_intents:
                components.extend([
                    "Brochure panel/page structure layer",
                    "Brochure information-density and navigation layer",
                ])
                workflow_steps.extend([
                    "Define brochure panels or pages and organize information into a logical reading sequence",
                    "Balance information density, imagery, hierarchy, and navigation across the brochure",
                ])
                data_flow.extend([
                    "Brochure brief → panel/page structure → information hierarchy → brochure specification",
                ])

            if "business_card" in design_intents:
                components.extend([
                    "Business-card front/back information hierarchy layer",
                    "Business-card print-production specification layer",
                ])
                workflow_steps.extend([
                    "Define front/back content hierarchy and essential contact information",
                    "Specify business-card dimensions, typography, spacing, and print-production requirements",
                ])
                data_flow.extend([
                    "Business-card brief → contact hierarchy → front/back specification → print-ready requirements",
                ])

            if "social_media_creative" in design_intents:
                components.extend([
                    "Social-media platform format and placement layer",
                    "Social-media feed/story/relevant-placement adaptation layer",
                ])
                workflow_steps.extend([
                    "Identify the intended social platform, placement, dimensions, and viewing context",
                    "Adapt composition, hierarchy, and readability to the selected social-media placement",
                ])
                data_flow.extend([
                    "Social-media brief → platform/placement requirements → adapted creative specification",
                ])

            if "marketing_creative" in design_intents:
                components.extend([
                    "Marketing offer and value-proposition hierarchy layer",
                    "Marketing conversion and call-to-action planning layer",
                ])
                workflow_steps.extend([
                    "Define the core offer, value proposition, audience benefit, and desired response",
                    "Design the message hierarchy around the intended marketing action and call to action",
                ])
                data_flow.extend([
                    "Marketing brief → offer/value proposition → CTA hierarchy → marketing creative specification",
                ])

            if "logo" in design_intents:
                components.extend([
                    "Logo concept exploration and symbol/wordmark planning layer",
                    "Logo simplicity, scalability, and monochrome validation layer",
                ])
                workflow_steps.extend([
                    "Develop brand-specific logo concepts derived from the client's identity, positioning, audience, and industry",
                    "Validate the selected logo concept for simplicity, memorability, scalability, and monochrome use",
                ])
                data_flow.extend([
                    "Brand context → logo concept exploration → simple memorable mark/wordmark → scalability and monochrome QA",
                ])

            if "brand_identity" in design_intents:
                components.extend([
                    "Brand-identity visual-system planning layer",
                    "Brand typography, color, imagery, and usage-rules layer",
                ])
                workflow_steps.extend([
                    "Define the visual identity system around the approved brand concept",
                    "Specify typography, color, imagery, graphic elements, and consistent usage rules",
                ])
                data_flow.extend([
                    "Brand context → identity concept → typography/color/imagery system → brand usage specification",
                ])

            if "general_graphic_design" in design_intents:
                components.append(
                    "General graphic-design intent and deliverable planning layer"
                )
                workflow_steps.append(
                    "Determine the appropriate graphic-design deliverable and creative direction from the project context"
                )
                data_flow.append(
                    "Graphic-design request → deliverable intent → project-specific creative specification"
                )

        if "web_design" in categories:
            components.extend([
                "Website requirements and information-architecture layer",
                "Website page, section, and navigation specification layer",
                "Responsive web design and accessibility specification layer",
                "Web design system and reusable component layer",
                "Website functionality and integration planning layer",
                "Website review, QA, and revision layer",
            ])

            workflow_steps.extend([
                "Analyze website goals, target audience, content, and functional requirements",
                "Define the sitemap, page hierarchy, navigation, and content structure",
                "Specify page layouts, sections, reusable components, and responsive behavior",
                "Define the website design system including typography, colors, spacing, buttons, forms, and states",
                "Plan required functionality, integrations, SEO, analytics, and technical implementation",
                "Review the website architecture for usability, accessibility, consistency, and requirements coverage",
                "Apply requested website design revisions",
            ])

            data_flow.extend([
                "Website requirements → sitemap and information architecture",
                "Information architecture → page and section specifications",
                "Page specifications → responsive component and design-system specification",
                "Website specification → functionality/integration/technical plan",
                "Website design output → QA/review → revision cycle",
            ])

        if "ui_ux_design" in categories:
            components.extend([
                "UX research and target-user/context analysis layer",
                "User-goal, task, and journey-planning layer",
                "Information-architecture and navigation layer",
                "User-flow and interaction-design layer",
                "UI screen, component, and state specification layer",
                "Responsive and platform-behavior specification layer",
                "Accessibility and usability validation layer",
                "Project-specific design-system and component-consistency layer",
                "UI/UX originality and anti-template validation layer",
                "Prototype, handoff, and implementation-specification layer",
                "UI/UX review, usability QA, and revision layer",
            ])

            workflow_steps.extend([
                "Analyze the product context, target users, user goals, and primary tasks",
                "Identify the key user journeys and task flows the experience must support",
                "Define the information architecture, navigation model, and content relationships",
                "Specify user flows, interaction patterns, transitions, and decision points",
                "Define required screens, components, interaction states, and edge cases",
                "Specify loading, empty, success, error, validation, disabled, and other relevant interface states",
                "Define responsive behavior and platform-specific interaction requirements",
                "Define accessibility and usability requirements for the intended users and platforms",
                "Develop a project-specific design system covering typography, color, spacing, components, and interaction rules",
                "Make UI/UX decisions from the project's own product context rather than reusing generic templates or patterns without justification",
                "Generate or coordinate wireframes, high-fidelity screens, and interactive prototypes as required",
                "Prepare implementation and design-handoff specifications where required",
                "Review the experience for usability, accessibility, consistency, completeness, and requirements coverage",
                "Check that the interface does not unnecessarily resemble a generic template or unrelated project",
                "Apply requested UI/UX revisions and revalidate affected flows and screens",
            ])

            data_flow.extend([
                "Product context and user goals → UX requirements and journey model",
                "User journeys → information architecture and navigation model",
                "Information architecture → user flows and interaction specifications",
                "User flows → screen/component/state specifications",
                "Screen specifications → responsive/platform and accessibility requirements",
                "Design system → consistent components and interaction rules",
                "Project context → project-specific UI/UX decisions → original interface direction",
                "UI/UX specification → wireframes/high-fidelity screens/prototype → implementation handoff",
                "Design output → usability/accessibility/consistency QA → review → revision cycle",
            ])

        # UI/UX intent-specific architecture
        if "ui_ux_design" in categories:

            if "mobile_app" in design_intents:
                components.extend([
                    "Mobile-platform interaction and navigation layer",
                    "Touch-first interaction and gesture-behavior specification layer",
                    "Mobile viewport, device-state, and responsive-behavior layer",
                ])

                workflow_steps.extend([
                    "Define mobile navigation patterns, touch targets, gestures, and platform-specific interaction behavior",
                    "Specify mobile viewport behavior, orientation considerations, device states, and relevant interruptions",
                    "Validate the mobile experience across required screen sizes and interaction contexts",
                ])

                data_flow.extend([
                    "Mobile product context → touch/navigation model → mobile screen and interaction specification",
                    "Mobile screen specification → device/responsive behavior → mobile usability validation",
                ])

            if "web_app" in design_intents:
                components.extend([
                    "Web-application interaction and navigation layer",
                    "Browser-responsive behavior specification layer",
                    "Web-application state and interaction validation layer",
                ])

                workflow_steps.extend([
                    "Define web-application navigation, browser interaction, and responsive behavior",
                    "Specify application states, persistent navigation, viewport behavior, and relevant browser contexts",
                    "Validate the web-application experience across required viewport sizes and interaction scenarios",
                ])

                data_flow.extend([
                    "Web-app context → application navigation and interaction model → responsive interface specification",
                    "Responsive interface specification → browser-state validation → web-app usability QA",
                ])

            if "dashboard" in design_intents:
                components.extend([
                    "Dashboard information-density and hierarchy layer",
                    "Dashboard filtering, table, chart, and data-interaction layer",
                    "Role-specific dashboard workflow and visibility layer",
                ])

                workflow_steps.extend([
                    "Identify the dashboard's primary decisions, metrics, information hierarchy, and user priorities",
                    "Define appropriate tables, charts, filters, search, sorting, drill-downs, and data-interaction patterns",
                    "Define role-specific views, permissions, visibility, and dashboard states where required",
                    "Validate information density, scanability, interaction efficiency, and decision-support usability",
                ])

                data_flow.extend([
                    "User decisions and priorities → dashboard information hierarchy → data-display and interaction specification",
                    "Dashboard interactions → filtered/drill-down views → role-specific usability validation",
                ])

            if "user_flow" in design_intents:
                components.extend([
                    "User-journey and task-flow mapping layer",
                    "Decision-point and alternate-path specification layer",
                    "Flow validation and edge-case layer",
                ])

                workflow_steps.extend([
                    "Map the primary user journeys from entry point through task completion",
                    "Identify decision points, alternate paths, dependencies, failure paths, and recovery paths",
                    "Validate each flow against user goals, business requirements, and relevant edge cases",
                ])

                data_flow.extend([
                    "User goals → journey map → task and decision flows",
                    "Decision flows → alternate/error/recovery paths → flow validation",
                ])

            if "wireframe" in design_intents:
                components.extend([
                    "Wireframe structure and content-hierarchy layer",
                    "Low-fidelity layout and navigation validation layer",
                ])

                workflow_steps.extend([
                    "Define wireframe-level structure, content hierarchy, navigation, and primary interactions before visual styling",
                    "Validate wireframes against user flows, information architecture, and required functionality",
                    "Resolve structural issues before progressing to higher-fidelity interface design",
                ])

                data_flow.extend([
                    "Information architecture → wireframe structure → flow and layout validation",
                ])

            if "prototype" in design_intents:
                components.extend([
                    "Interactive prototype and transition layer",
                    "Prototype testing-scenario layer",
                    "Interaction-fidelity validation layer",
                ])

                workflow_steps.extend([
                    "Determine the interaction fidelity required for the prototype and the behaviors that must be represented",
                    "Define transitions, interactive states, feedback, and representative task scenarios",
                    "Validate the prototype against the intended user flows and test scenarios",
                ])

                data_flow.extend([
                    "User flows → prototype interactions and transitions → task-scenario validation",
                ])

            if "redesign" in design_intents:
                components.extend([
                    "Existing-experience audit and pain-point analysis layer",
                    "Redesign opportunity and change-prioritization layer",
                    "Behavior-preservation and migration consideration layer",
                ])

                workflow_steps.extend([
                    "Audit the existing experience, known pain points, constraints, and required existing behaviors",
                    "Identify redesign opportunities and prioritize changes according to user and product requirements",
                    "Distinguish behavior that should be retained, changed, removed, or newly introduced",
                    "Validate the redesigned experience against the original problems and target user goals",
                ])

                data_flow.extend([
                    "Existing experience → pain-point and constraint analysis → redesign opportunities",
                    "Redesign decisions → revised flows and interfaces → before/after usability validation",
                ])

            if "design_system" in design_intents:
                components.extend([
                    "Design-token and visual-foundation layer",
                    "Reusable component and variant architecture layer",
                    "Component-state and usage-guidance layer",
                    "Design-system governance and consistency layer",
                ])

                workflow_steps.extend([
                    "Define project-specific design tokens for typography, color, spacing, sizing, elevation, and other required foundations",
                    "Define reusable components, variants, interaction states, and composition rules",
                    "Document component usage, accessibility requirements, and appropriate reuse boundaries",
                    "Validate design-system consistency across the required product surfaces",
                ])

                data_flow.extend([
                    "Product requirements → design foundations and tokens → reusable component architecture",
                    "Component architecture → usage/state rules → product-wide consistency validation",
                ])

            if "ux_research" in design_intents:
                components.extend([
                    "UX research objective and evidence layer",
                    "User-segment, task, and research-method layer",
                    "Research findings and insight-synthesis layer",
                ])

                workflow_steps.extend([
                    "Define the research questions, target users, tasks, assumptions, and evidence requirements",
                    "Select appropriate research methods and structure the required research activities",
                    "Synthesize observed findings into user needs, pain points, behavioral patterns, and design implications",
                    "Trace major UX decisions back to relevant research evidence where available",
                ])

                data_flow.extend([
                    "Research objectives → user/task evidence → findings and insights",
                    "Research findings → UX requirements and design implications → experience decisions",
                ])

            if "usability" in design_intents:
                components.extend([
                    "Usability evaluation and task-validation layer",
                    "Heuristic and interaction-friction analysis layer",
                    "Usability findings and remediation layer",
                ])

                workflow_steps.extend([
                    "Define representative usability tasks, success criteria, and evaluation scenarios",
                    "Evaluate the experience for usability friction, interaction problems, heuristic issues, and task-completion barriers",
                    "Prioritize usability findings according to their impact on the intended user tasks",
                    "Apply remediation and revalidate affected flows and interface states",
                ])

                data_flow.extend([
                    "User tasks → usability evaluation → friction and issue findings",
                    "Usability findings → remediation decisions → revalidation",
                ])

            if "general_ui_ux" in design_intents:
                workflow_steps.extend([
                    "Determine the appropriate UI/UX design scope and deliverables from the project's specific context and requirements",
                    "Select the appropriate combination of research, flows, wireframes, interface design, prototyping, and validation activities",
                ])

        if "figma_automation" in categories:
            components.extend([
                "Figma integration layer",
                "Authorized Figma workspace connection",
                "Figma design creation/modification workflow",
            ])
            integrations.append("Figma (authorized integration/API/plugin/MCP where supported)")

            workflow_steps.extend([
                "Verify authorized Figma connection and required permissions",
                "Create or modify the design in the authorized Figma workspace",
                "Validate Figma output against the design specification",
                "Prepare Figma sharing/export/delivery output",
            ])

            security_considerations.extend([
                "Keep Figma OAuth tokens and credentials outside client-visible outputs.",
                "Use only authorized Figma workspaces and least-privilege permissions.",
            ])

        if "interior_design" in categories:
            components.extend([
                "Interior-design project-context and lifestyle analysis layer",
                "Existing-conditions, measurements, and spatial-constraint analysis layer",
                "Functional zoning, circulation, and space-planning layer",
                "Project-specific interior concept and mood-board direction layer",
                "Furniture, materials, finishes, color, and styling specification layer",
                "Lighting and architectural-elements planning layer",
                "Interior visualization and presentation-requirements layer",
                "Interior originality and anti-template validation layer",
                "Interior review, revision, and client-approval layer",
                "Professional interior-design tool handoff layer",
            ])

            workflow_steps.extend([
                "Analyze the property, room or commercial-space context, users, lifestyle, purpose, and functional goals",
                "Capture required room dimensions, ceiling heights, openings, fixed elements, existing conditions, and known technical constraints",
                "Define functional zones, circulation paths, furniture clearances, focal points, storage, privacy, accessibility, and activity relationships",
                "Develop a project-specific interior design concept, atmosphere, visual direction, and mood board from the confirmed requirements",
                "Plan furniture, fixtures, appliances, storage, decorative elements, materials, finishes, and color relationships appropriate to the project",
                "Develop natural and artificial lighting requirements, lighting layers, fixture direction, controls, and desired atmosphere",
                "Identify architectural elements, built-ins, partitions, ceilings, joinery, doors, windows, and other features requiring design or modification",
                "Define required visual outputs such as floor plans, elevations, 3D views, walkthroughs, renders, or presentation imagery",
                "Validate that the concept, mood board, layout, materials, and visual direction are project-specific rather than generic or template-driven",
                "Prepare requirements and structured design specifications for authorized professional interior-design, BIM, CAD, modelling, or visualization platforms",
                "Review the proposed design against functional, spatial, aesthetic, technical, originality, and client requirements",
                "Apply approved revisions and revalidate affected design decisions before handoff",
            ])

            data_flow.extend([
                "Project context + users + lifestyle → interior requirements",
                "Measurements + existing conditions + constraints → spatial model and planning requirements",
                "Functional requirements → zoning + circulation + furniture layout",
                "Project requirements → interior concept + mood board + visual direction",
                "Interior concept → furniture/material/finish/color/lighting specification",
                "Design specification → visualization and professional-tool requirements",
                "Design outputs → originality + requirement QA → client review",
                "Client feedback → approved revisions → final interior handoff",
            ])

            intent_workflows = {
                "full_interior_design": [
                    "Coordinate complete interior design across space planning, concept, furniture, materials, lighting, architectural details, visualization, and review",
                ],
                "room_design": [
                    "Develop a complete design direction for the specified room while coordinating function, atmosphere, furniture, materials, lighting, and visual outputs",
                ],
                "living_room": [
                    "Prioritize living-room seating composition, circulation, focal points, atmosphere, lighting, materials, and social-use requirements",
                ],
                "bedroom": [
                    "Prioritize bedroom privacy, sleeping, storage, circulation, bedside functions, lighting, comfort, and material atmosphere",
                ],
                "kitchen": [
                    "Prioritize kitchen work zones, workflow, cabinetry, appliances, storage, clearances, surfaces, lighting, and material durability",
                ],
                "bathroom": [
                    "Prioritize bathroom fixture layout, circulation, plumbing constraints, storage, moisture-resistant materials, lighting, and privacy",
                ],
                "office_commercial": [
                    "Prioritize workspace functions, user circulation, zoning, ergonomics, privacy, branding where applicable, lighting, and commercial durability",
                ],
                "space_planning": [
                    "Prioritize accurate dimensions, zoning, circulation, furniture clearances, adjacency relationships, and efficient use of available space",
                ],
                "redesign": [
                    "Identify existing conditions to retain, replace, or modify and establish a revised concept without losing confirmed functional requirements",
                ],
                "interior_styling": [
                    "Prioritize furniture styling, decorative elements, color, materials, lighting atmosphere, visual balance, and project-specific character",
                ],
                "furniture_selection": [
                    "Prioritize furniture requirements, dimensions, placement, clearances, functional suitability, material relationships, and procurement constraints",
                ],
                "materials_finishes": [
                    "Prioritize flooring, walls, ceilings, cabinetry, worktops, fabrics, metals, woods, tiles, durability, maintenance, and visual coordination",
                ],
                "lighting_design": [
                    "Prioritize natural-light conditions, ambient/task/accent layers, fixture direction, controls, color temperature, and intended atmosphere",
                ],
                "general_interior_design": [
                    "Determine the appropriate interior-design scope, deliverables, professional-tool requirements, and review process from the project context",
                ],
            }

            for intent in design_intents:
                if intent in intent_workflows:
                    workflow_steps.extend(intent_workflows[intent])

            integrations.append(
                "Professional interior-design ecosystem (Coohom, SketchUp, Revit, AutoCAD, 3D and visualization platforms) "
                "through authorized and technically supported integration methods"
            )

        if "coohom_automation" in categories:
            components.append("Coohom integration layer")
            integrations.append("Coohom (authorized integration/import/export/automation method where supported)")

            workflow_steps.extend([
                "Verify available Coohom integration capabilities and authorized access",
                "Transfer or construct the approved design specification in the supported workflow",
                "Generate or obtain supported Coohom visualization output",
                "Review and prepare visualization deliverables",
            ])

            security_considerations.append(
                "Protect Coohom account credentials, sessions, and integration tokens."
            )

        if "3d_visualization" in categories:
            components.extend([
                "3D scene/model preparation layer",
                "3D visualization/rendering workflow",
                "3D output quality-review layer",
            ])

            workflow_steps.extend([
                "Prepare the required 3D scene, model, materials, lighting, and camera requirements",
                "Generate supported 3D visualizations or renders",
                "Review visual output for completeness and consistency",
                "Regenerate or revise visualizations when requirements are not satisfied",
            ])

            data_flow.extend([
                "Design requirements → 3D scene/model specification",
                "3D specification → rendering/visualization platform",
                "Rendered output → quality review → final deliverable",
            ])

        if "cad_design" in categories:
            components.extend([
                "CAD/technical-design workflow layer",
                "Architectural drawing/model specification layer",
                "CAD validation and export layer",
            ])

            integrations.append(
                "CAD/3D design platform (e.g. AutoCAD/Revit or another supported professional platform)"
            )

            workflow_steps.extend([
                "Analyze architectural and technical drawing requirements",
                "Create or coordinate CAD/model specifications",
                "Validate drawing/model structure and required outputs",
                "Prepare supported CAD/model exports for delivery",
            ])

            data_flow.extend([
                "Architectural requirements → CAD/model specification",
                "CAD/model specification → professional design platform",
                "CAD/model output → validation → export/delivery",
            ])

        automation_categories = {
            "crm_automation",
            "database",
            "api_integration",
            "webhook",
            "chatbot",
            "ai_agent",
            "document_automation",
            "workflow_automation",
        }

        if categories.intersection(automation_categories):
            workflow_steps.append("Receive or detect the triggering event")
            workflow_steps.append("Validate incoming information")

            if "crm_automation" in categories:
                workflow_steps.append("Create or update the relevant CRM record")

            if "database" in categories:
                workflow_steps.append("Store or retrieve structured data")

            if "workflow_automation" in categories:
                workflow_steps.append("Apply workflow rules and conditional logic")

            if "chatbot" in categories:
                workflow_steps.append("Generate or route the appropriate response")

            if "ai_agent" in categories:
                workflow_steps.append("Evaluate context and select the appropriate action")

            workflow_steps.append("Execute approved automation actions")
            workflow_steps.append("Log the workflow result")
            workflow_steps.append("Handle exceptions and escalation")

            data_flow.append("Trigger event → automation input")
            data_flow.append("Automation input → validation")
            data_flow.append("Validated data → workflow processing")
            data_flow.append("Workflow processing → external systems/actions")
            data_flow.append("Execution result → logging and reporting")

        if classification.complexity in {"medium", "high"}:
            human_approval_points.append(
                "Require human review for high-impact or irreversible actions."
            )

        human_approval_points.append(
            "Escalate uncertain or exceptional cases to a human."
        )

        security_considerations.extend(
            [
                "Protect API keys, OAuth tokens, and other credentials.",
                "Use authenticated and encrypted integrations.",
                "Apply least-privilege access where supported.",
                "Maintain audit logs for important workflow actions.",
            ]
        )

        assumptions.append(
            "External platforms and credentials will be confirmed during requirements discovery."
        )
        assumptions.append(
            "The preliminary architecture will be refined after complete requirements are confirmed."
        )

        summary = (
            f"Preliminary architecture for '{request.client_name or 'client'}' "
            f"covering {', '.join(classification.categories)}."
        )

        if requirements is not None:
            known_count = len(requirements.known_requirements)
            missing_count = len(requirements.missing_information)

            assumptions.append(
                "Architecture incorporates the requirements assessment "
                f"({known_count} known items, {missing_count} unresolved items)."
            )

            for domain, questions in requirements.domain_requirements.items():
                if questions:
                    assumptions.append(
                        f"Domain requirements identified for {domain}: "
                        f"{len(questions)} requirement areas."
                    )

        plan = ArchitecturePlan(
            project_summary=summary,
            components=components,
            workflow_steps=workflow_steps,
            data_flow=data_flow,
            integrations=integrations,
            human_approval_points=human_approval_points,
            security_considerations=security_considerations,
            assumptions=assumptions,
        )

        self.state.set_agent(self.name)
        self.state.set_action("architecture_design")

        return plan


architect_agent = ArchitectAgent()
