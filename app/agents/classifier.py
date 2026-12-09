"""Project classification agent for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.models import ClientRequest
from app.core.state import EngineState, engine_state
from app.agents.requirements import RequirementsAssessment


@dataclass
class ProjectClassification:
    """Structured classification of an automation project."""

    categories: List[str] = field(default_factory=list)
    complexity: str = "unknown"
    required_agents: List[str] = field(default_factory=list)
    required_capabilities: List[str] = field(default_factory=list)
    potential_tools: List[str] = field(default_factory=list)
    design_intents: List[str] = field(default_factory=list)
    confidence: float = 0.0


class ClassifierAgent:
    """Classify automation projects and identify required capabilities."""

    name = "classifier"

    KEYWORDS = {
        "prompt_engineering": (
            "prompt",
            "prompt engineering",
            "prompt optimization",
        ),
        "chatbot": (
            "chatbot",
            "chat bot",
            "customer service bot",
            "virtual assistant",
        ),
        "crm_automation": (
            "crm",
            "lead",
    
            "customer relationship",
        ),
        "workflow_automation": (
            "workflow",
            "automate",
            "automation",
            "follow-up",
            "follow up",
        ),
        "ai_agent": (
            "ai agent",
            "agent",
            "autonomous",
        ),
        "api_integration": (
            "api",
            "integration",
            "integrate",
        ),
        "webhook": (
            "webhook",
            "web hook",
            "event trigger",
        ),
        "database": (
            "database",
            "table",
            "record",
            "sql",
        ),
        "document_automation": (
            "document",
            "pdf",
            "invoice",
            "extract",
            "data extraction",
        ),
        "graphic_design": (
            "graphic design",
            "graphic designer",
            "flyer design",
            "design a flyer",
            "create a flyer",
            "promotional flyer",
            "event flyer",
            "business flyer",
            "social media flyer",
            "poster design",
            "poster",
            "banner design",
            "brochure design",
            "business card",
            "business card design",
            "social media design",
            "social media creative",
            "instagram creative",
            "instagram marketing creative",
            "facebook creative",
            "facebook marketing creative",
            "whatsapp flyer",
            "whatsapp creative",
            "marketing creative",
            "marketing design",
            "advertising creative",
            "advertisement design",
            "advertising design",
            "logo",
            "logo design",
            "brand logo",
            "brand identity",
            "visual identity",
        ),
        "web_design": (
            "web design",
            "website redesign",
            "web page design",
            "webpage design",
            "landing page design",
            "business website",
            "corporate website",
            "professional website",
            "real estate website",
            "portfolio website",
            "marketing website",
            "ecommerce website",
            "e-commerce website",
        ),
        "ui_ux_design": (
            "ui/ux",
            "ui ux",
            "user interface",
            "user experience",
            "ux design",
            "ui design",
            "app design",
            "website design",
            "mobile app design",
            "mobile app",
            "mobile application",
            "ios app",
            "android app",
            "web app",
            "web application",
            "user flow",
            "user flows",
            "user journey",
            "user journeys",
            "wireframe",
            "wireframes",
            "prototype",
            "prototyping",
            "design system",
            "design systems",
            "component library",
            "ux research",
            "user research",
            "usability testing",
            "usability test",
            "usability review",
            "usability audit",
            "heuristic evaluation",
            "ux audit",
        ),
        "figma_automation": (
            "figma",
            "figma automation",
            "figma file",
            "figma workspace",
        ),
        "interior_design": (
            "interior design",
            "interior",
            "room design",
            "home interior",
            "house interior",
            "living room",
            "bedroom",
            "bedroom interior",
            "kitchen",
            "kitchen interior",
            "bathroom",
            "bathroom interior",
            "office interior",
            "commercial interior",
            "interior layout",
            "space planning",
            "space plan",
            "room layout",
            "layout of a room",
            "layout of my room",
            "layout of a new office",
            "office layout",
            "furniture selection",
            "select furniture",
            "select furniture and finishes",
            "furniture planning",
            "furniture layout",
            "interior styling",
            "interior materials",
            "material selection",
            "materials selection",
            "finish selection",
            "interior lighting",
            "lighting design",
            "room lighting",
            "lighting plan",
            "room lighting plan",
            "interior redesign",
            "redesign my interior",
            "redesign the interior",
            "interior renovation",
        ),
        "coohom_automation": (
            "coohom",
            "coohom design",
            "coohom automation",
        ),
        "3d_visualization": (
            "3d visualization",
            "3d visualisation",
            "3d render",
            "3d rendering",
            "3d design",
            "architectural visualization",
            "architectural visualisation",
            "architectural render",
            "architectural rendering",
            "3d house",
            "3d home",
            "3d interior",
            "render it in 3d",
            "render in 3d",
            "3d rendering",
            "3d render",
            "3d visualization",
            "3d visualisation",
            "rendering",
            "architectural visualization",
            "architectural visualisation",
        ),
        "cad_design": (
            "cad",
            "autocad",
            "revit",
            "technical drawing",
            "architectural drawing",
        ),
        "digital_marketing": (
            "digital marketing",
            "digital marketing strategy",
            "marketing strategy",
            "marketing campaign",
            "marketing campaigns",
            "advertising strategy",
            "advertising campaign",
            "advertising campaigns",
            "performance marketing",
            "social media marketing",
            "social media strategy",
            "content marketing",
            "email marketing",
            "search engine marketing",
            "search marketing",
            "seo strategy",
            "lead generation",
            "lead generation campaign",
            "customer acquisition",
            "customer acquisition strategy",
            "conversion optimization",
            "conversion rate optimization",
            "conversion rate",
            "marketing funnel",
            "sales funnel",
            "retention marketing",
            "remarketing",
            "retargeting",
            "campaign optimization",
            "campaign performance",
            "marketing performance",
            "marketing analytics",
        ),
        "data_analysis": (
            "data analysis",
            "data analytics",
            "analyze data",
            "analyse data",
            "data analyst",
            "analytics",
            "statistical analysis",
            "statistics",
            "kpi analysis",
            "business intelligence",
            "bi analysis",
            "trend analysis",
            "data visualization",
            "data visualisation",
            "dashboard",
            "dataset analysis",
        ),
    }

    AGENT_MAP = {
        "prompt_engineering": ["prompt_engineer"],
        "chatbot": ["workflow_engineer", "prompt_engineer"],
        "crm_automation": ["workflow_engineer", "integration_engineer"],
        "workflow_automation": ["workflow_engineer"],
        "ai_agent": ["prompt_engineer", "workflow_engineer"],
        "api_integration": ["integration_engineer"],
        "webhook": ["integration_engineer"],
        "database": ["integration_engineer"],
        "document_automation": ["workflow_engineer", "integration_engineer"],
        "digital_marketing": ["marketing_strategy_engineer"],
    }


    CAPABILITY_MAP = {
        "prompt_engineering": ["llm", "prompt_engineering"],
        "chatbot": ["llm", "messaging", "workflow_engine"],
        "crm_automation": ["crm", "database", "workflow_engine"],
        "workflow_automation": ["workflow_engine"],
        "ai_agent": ["llm", "workflow_engine"],
        "api_integration": ["http_api"],
        "webhook": ["webhook"],
        "database": ["database"],
        "document_automation": ["document_processor", "llm", "workflow_engine"],
        "digital_marketing": ["digital_marketing"],
        "web_design": ["web_design"],
        "graphic_design": ["graphic_design"],
        "web_design": ["web_design"],
        "graphic_design": ["graphic_design"],
        "ui_ux_design": ["ui_ux_design"],
        "figma_automation": ["figma_automation"],
        "interior_design": ["interior_design"],
        "coohom_automation": ["coohom_automation"],
        "3d_visualization": ["3d_visualization"],
        "cad_design": ["cad_design"],
        "data_analysis": ["data_analysis"],
    }
    GRAPHIC_DESIGN_INTENTS = {
        "flyer": (
            "flyer",
            "flyer design",
            "design a flyer",
            "create a flyer",
            "promotional flyer",
            "event flyer",
            "business flyer",
            "social media flyer",
        ),
        "poster": (
            "poster",
            "poster design",
        ),
        "banner": (
            "banner",
            "banner design",
        ),
        "brochure": (
            "brochure",
            "brochure design",
        ),
        "business_card": (
            "business card",
            "business card design",
        ),
        "social_media_creative": (
            "social media creative",
            "social media design",
            "instagram creative",
            "instagram marketing creative",
            "facebook creative",
            "facebook marketing creative",
            "whatsapp flyer",
            "whatsapp creative",
        ),
        "marketing_creative": (
            "marketing creative",
            "marketing design",
            "advertising creative",
            "advertisement design",
            "advertising design",
        ),
        "logo": (
            "logo",
            "logo design",
            "brand logo",
        ),
        "brand_identity": (
            "brand identity",
            "visual identity",
            "brand identity design",
        ),
    }

    DIGITAL_MARKETING_INTENTS = {
        "strategy": (
            "digital marketing strategy",
            "marketing strategy",
            "marketing plan",
            "marketing planning",
        ),
        "social_media": (
            "social media marketing",
            "social media strategy",
            "social media campaign",
        ),
        "content_marketing": (
            "content marketing",
            "content strategy",
            "content marketing strategy",
        ),
        "email_marketing": (
            "email marketing",
            "email campaign",
            "email marketing campaign",
        ),
        "seo": (
            "seo strategy",
            "search engine optimization",
            "search engine marketing",
            "search marketing",
        ),
        "paid_advertising": (
            "paid advertising",
            "advertising strategy",
            "advertising campaign",
            "ad campaign",
            "performance marketing",
            "paid media",
        ),
        "lead_generation": (
            "lead generation",
            "lead generation campaign",
            "lead generation strategy",
        ),
        "customer_acquisition": (
            "customer acquisition",
            "customer acquisition strategy",
            "acquisition campaign",
        ),
        "conversion_optimization": (
            "conversion optimization",
            "conversion rate optimization",
            "conversion optimization strategy",
            "conversion rate",
            "optimize conversion",
            "optimize conversions",
            "improve conversion rate",
            "improve conversions",
        ),
        "funnel": (
            "marketing funnel",
            "sales funnel",
            "conversion funnel",
            "funnel strategy",
        ),
        "retention": (
            "retention marketing",
            "customer retention",
            "retention strategy",
            "remarketing",
            "retargeting",
        ),
        "campaign_optimization": (
            "campaign optimization",
            "marketing optimization",
            "campaign performance optimization",
        ),
        "marketing_analytics": (
            "marketing analytics",
            "marketing campaign analytics",
            "marketing performance analysis",
            "campaign performance analysis",
            "marketing campaign performance",
            "campaign performance",
            "marketing performance",
        ),
    }

    INTERIOR_DESIGN_INTENTS = {
        "full_interior_design": (
            "interior design",
            "design the interior",
            "design an interior",
            "interior concept",
            "complete interior design",
        ),
        "room_design": (
            "room design",
            "design a room",
            "room interior",
        ),
        "living_room": (
            "living room design",
            "living room interior",
            "design my living room",
        ),
        "bedroom": (
            "bedroom design",
            "bedroom interior",
            "design my bedroom",
        ),
        "kitchen": (
            "kitchen design",
            "kitchen interior",
            "design my kitchen",
        ),
        "bathroom": (
            "bathroom design",
            "bathroom interior",
            "design my bathroom",
        ),
        "office_commercial": (
            "office interior",
            "office design",
            "commercial interior",
            "commercial space design",
            "workspace design",
        ),
        "space_planning": (
            "space planning",
            "space plan",
            "space layout",
            "room layout",
            "interior layout",
            "layout of a room",
            "layout of my room",
            "layout of a new office",
            "office layout",
        ),
        "redesign": (
            "interior redesign",
            "redesign my interior",
            "redesign the interior",
            "redesign my house interior",
            "redesign my living room",
            "redesign my bedroom",
            "redesign my kitchen",
            "redesign my bathroom",
            "renovate the interior",
            "interior renovation",
        ),
        "interior_styling": (
            "interior styling",
            "style my room",
            "room styling",
            "home styling",
        ),
        "furniture_selection": (
            "furniture selection",
            "select furniture",
            "furniture layout",
            "furniture planning",
        ),
        "materials_finishes": (
            "materials selection",
            "material selection",
            "finish selection",
            "finishes",
            "interior materials",
        ),
        "lighting_design": (
            "lighting design",
            "interior lighting",
            "room lighting",
            "lighting plan",
        ),
    }

    THREE_D_VISUALIZATION_INTENTS = {
    "architectural_visualization": (
        "architectural visualization",
        "architectural visualisation",
        "architectural render",
        "architectural rendering",
        "building visualization",
        "building visualisation",
        "house visualization",
        "house visualisation",
    ),
    "interior_visualization": (
        "interior visualization",
        "interior visualisation",
        "interior render",
        "interior rendering",
        "room visualization",
        "room visualisation",
        "room render",
        "room rendering",
        "render it in 3d",
        "render in 3d",
    ),
    "product_visualization": (
        "product visualization",
        "product visualisation",
        "product render",
        "product rendering",
        "3d product",
        "3d product render",
    ),
    "environment_visualization": (
        "environment visualization",
        "environment visualisation",
        "environment render",
        "scene visualization",
        "scene visualisation",
        "3d environment",
    ),
    "3d_modeling": (
        "3d modeling",
        "3d modelling",
        "3d model",
        "3d modeling design",
        "3d modelling design",
        "model in 3d",
        "create a 3d model",
    ),
    "rendering": (
        "3d rendering",
        "3d render",
        "render a 3d",
        "render this in 3d",
        "render the model",
        "render the scene",
        "rendering",
    ),
    "animation_walkthrough": (
        "3d animation",
        "3d walkthrough",
        "3d walk through",
        "architectural walkthrough",
        "virtual walkthrough",
        "interior walkthrough",
        "flythrough",
        "fly-through",
    ),
}


    CAD_DESIGN_INTENTS = {
    "2d_drafting": (
        "2d drafting",
        "2d drawing",
        "2d cad",
        "draft in autocad",
        "autocad drafting",
        "cad drafting",
    ),
    "architectural_drawing": (
        "architectural drawing",
        "architectural drawings",
        "architectural plan",
        "architectural plans",
        "floor plan",
        "floor plan drawing",
        "floor plans",
        "elevation drawing",
        "elevation drawings",
        "section drawing",
        "section drawings",
    ),
    "bim_modeling": (
        "bim",
        "bim modeling",
        "bim modelling",
        "revit model",
        "revit modeling",
        "revit modelling",
        "building information model",
        "building information modelling",
    ),
    "technical_drawing": (
        "technical drawing",
        "technical drawings",
        "engineering drawing",
        "engineering drawings",
        "construction drawing",
        "construction drawings",
        "technical documentation",
    ),
    "cad_documentation": (
        "cad documentation",
        "cad document",
        "cad documents",
        "cad sheets",
        "drawing sheets",
        "construction documentation",
        "technical documentation",
    ),
    "cad_conversion_export": (
        "cad conversion",
        "convert cad",
        "cad export",
        "export cad",        "export it to dwg",

        "export to dwg",
        "export to dxf",
        "dwg export",
        "dxf export",
        "cad file conversion",
    ),
}


    UI_UX_INTENTS = {
        "mobile_app": (
            "mobile app",
            "mobile application",
            "mobile banking app",
            "mobile finance app",
            "mobile interface",
            "mobile ui",
            "mobile ux",
            "ios app",
            "android app",
        ),
        "web_app": (
            "web app",
            "web application",
            "web interface",
            "web ui",
            "web ux",
        ),
        "dashboard": (
            "dashboard interface",
            "dashboard ui",
            "dashboard ux",
            "dashboard design",
            "design a dashboard",
            "design the dashboard",
            "redesign the dashboard",
            "dashboard",
        ),
        "user_flow": (
            "user flow",
            "user flows",
            "user journey",
            "user journeys",
            "customer journey",
            "task flow",
            "task flows",
        ),
        "wireframe": (
            "wireframe",
            "wireframes",
            "wireframe design",
            "wireframing",
        ),
        "prototype": (
            "prototype",
            "prototypes",
            "prototyping",
            "interactive prototype",
            "high-fidelity prototype",
        ),
        "redesign": (
            "ui redesign",
            "ux redesign",
            "redesign the ui",
            "redesign the ux",
            "redesign the interface",
            "redesign the user experience",
        ),
        "design_system": (
            "design system",
            "design systems",
            "ui design system",
            "component library",
            "ui component library",
        ),
        "ux_research": (
            "ux research",
            "user research",
            "user interviews",
            "usability research",
            "user research study",
        ),
        "usability": (
            "usability testing",
            "usability test",
            "usability review",
            "usability audit",
            "heuristic evaluation",
            "ux audit",
        ),
    }

    TOOL_MAP = {
        "prompt_engineering": ["llm"],
        "chatbot": ["llm", "messaging", "workflow_engine"],
        "crm_automation": ["crm", "database", "workflow_engine"],
        "workflow_automation": ["workflow_engine"],
        "ai_agent": ["llm", "workflow_engine"],
        "api_integration": ["http_api"],
        "webhook": ["webhook"],
        "database": ["database"],
        "document_automation": ["document_processor", "llm", "workflow_engine"],
        "ui_ux_design": ["ui_ux_design"],
        "figma_automation": ["figma_automation"],
        "interior_design": ["interior_design"],
        "coohom_automation": ["coohom_automation"],
        "3d_visualization": ["3d_visualization"],
        "cad_design": ["cad_design"],
        "data_analysis": ["data_analysis"],
    }

    def __init__(self, state: Optional[EngineState] = None) -> None:
        self.state = state or engine_state

    @staticmethod
    def _resolve_design_category_conflicts(
        text: str,
        categories: List[str],
    ) -> List[str]:
        """Resolve clear design-versus-analysis classification conflicts."""

        design_language = (
            "design",
            "redesign",
            "prototype",
            "wireframe",
            "user interface",
            "ui",
            "ux",
            "user experience",
        )

        website_language = (
            "website",
            "web page",
            "webpage",
            "landing page",
        )

        dashboard_design_language = (
            "dashboard interface",
            "dashboard ui",
            "dashboard ux",
            "dashboard design",
            "design a dashboard",
            "design the dashboard",
            "redesign the dashboard",
        )

        ui_ux_redesign_language = (
            "ui redesign",
            "ux redesign",
            "redesign the ui",
            "redesign the ux",
            "redesign the interface",
            "redesign the user experience",
            "user experience redesign",
            "user interface redesign",
        )

        is_design_request = any(
            phrase in text for phrase in design_language
        )
        is_ui_ux_redesign = (
            "redesign" in text
            and any(
                phrase in text
                for phrase in (
                    "ui",
                    "ux",
                    "user interface",
                    "user experience",
                )
            )
        )


        mobile_app_design_request = (
            any(phrase in text for phrase in ("mobile app", "mobile application"))
            or (
                "mobile" in text
                and any(phrase in text for phrase in ("app", "application"))
                and is_design_request
            )
        )

        dashboard_design_request = (
            "dashboard" in text
            and is_design_request
        )

        if (
            "ui_ux_design" not in categories
            and (
                any(
                    phrase in text
                    for phrase in ui_ux_redesign_language
                )
                or is_ui_ux_redesign
                or mobile_app_design_request
                or dashboard_design_request
            )
        ):
            categories.append("ui_ux_design")

        if (
            "data_analysis" in categories
            and "ui_ux_design" not in categories
            and (
                any(phrase in text for phrase in dashboard_design_language)
                or (
                    "dashboard" in text
                    and is_design_request
                    and any(
                        phrase in text
                        for phrase in (
                            "interface",
                            "screen",
                            "user flow",
                            "wireframe",
                            "prototype",
                        )
                    )
                )
            )
        ):
            categories.remove("data_analysis")
            categories.append("ui_ux_design")

        if (
            "web_design" not in categories
            and "ui_ux_design" not in categories
            and any(phrase in text for phrase in website_language)
            and any(
                phrase in text
                for phrase in (
                    "redesign",
                    "design",
                    "create",
                    "build",
                    "develop",
                )
            )
        ):
            categories.append("web_design")

        marketing_lead_generation = (
            "digital_marketing" in categories
            and any(
                phrase in text
                for phrase in (
                    "lead generation",
                    "lead generation campaign",
                    "lead generation strategy",
                )
            )
        )

        crm_context = any(
            phrase in text
            for phrase in (
                "crm",
                "customer relationship",
                "crm system",
                "customer database",
                "lead management",
                "lead follow-up",
                "follow up leads",
                "follow-up leads",
            )
        )

        if (
            marketing_lead_generation
            and "crm_automation" in categories
            and not crm_context
        ):
            categories.remove("crm_automation")

        return categories

    def classify(
        self,
        request: ClientRequest,
        assessment: Optional[RequirementsAssessment] = None,
    ) -> ProjectClassification:
        """Classify a client request using transparent keyword rules."""

        text = request.raw_request.lower()

        categories: List[str] = []
        required_agents: List[str] = []
        required_capabilities: List[str] = []
        potential_tools: List[str] = []
        design_intents: List[str] = []

        for category, keywords in self.KEYWORDS.items():
            if any(keyword in text for keyword in keywords):
                categories.append(category)

        categories = self._resolve_design_category_conflicts(
            text=text,
            categories=categories,
        )

        if not categories:
            categories.append("general_automation")

        for category in categories:
            for agent in self.AGENT_MAP.get(category, []):
                if agent not in required_agents:
                    required_agents.append(agent)

            for capability in self.CAPABILITY_MAP.get(category, []):
                if capability not in required_capabilities:
                    required_capabilities.append(capability)

            for tool in self.TOOL_MAP.get(category, []):
                if tool not in potential_tools:
                    potential_tools.append(tool)

        if "graphic_design" in categories:
            for intent, keywords in self.GRAPHIC_DESIGN_INTENTS.items():
                if any(keyword in text for keyword in keywords):
                    design_intents.append(intent)

            if not design_intents:
                design_intents.append("general_graphic_design")

        if "digital_marketing" in categories:
            for intent, keywords in self.DIGITAL_MARKETING_INTENTS.items():
                if any(keyword in text for keyword in keywords):
                    design_intents.append(intent)

            if not design_intents:
                design_intents.append("general_digital_marketing")

        if "interior_design" in categories:
            for intent, keywords in self.INTERIOR_DESIGN_INTENTS.items():
                if any(keyword in text for keyword in keywords):
                    design_intents.append(intent)

            if not design_intents:
                design_intents.append("general_interior_design")

        if "3d_visualization" in categories:
            category_intents = []
            for intent, keywords in self.THREE_D_VISUALIZATION_INTENTS.items():
                if any(keyword in text for keyword in keywords):
                    category_intents.append(intent)
            if not category_intents:
                category_intents.append("general_3d_visualization")
            for intent in category_intents:
                if intent not in design_intents:
                    design_intents.append(intent)

        if "cad_design" in categories:
            category_intents = []
            for intent, keywords in self.CAD_DESIGN_INTENTS.items():
                if any(keyword in text for keyword in keywords):
                    category_intents.append(intent)
            if not category_intents:
                category_intents.append("general_cad_design")
            for intent in category_intents:
                if intent not in design_intents:
                    design_intents.append(intent)

        if "ui_ux_design" in categories:
            for intent, keywords in self.UI_UX_INTENTS.items():
                if any(keyword in text for keyword in keywords):
                    design_intents.append(intent)

            if (
                "redesign" not in design_intents
                and "redesign" in text
                and any(
                    phrase in text
                    for phrase in (
                        "ui",
                        "ux",
                        "user interface",
                        "user experience",
                    )
                )
            ):
                design_intents.append("redesign")

            if not design_intents:
                design_intents.append("general_ui_ux")

        complexity = self._estimate_complexity(
            categories=categories,
            assessment=assessment,
        )

        confidence = self._estimate_confidence(
            text=text,
            categories=categories,
        )

        classification = ProjectClassification(
            categories=categories,
            complexity=complexity,
            required_agents=required_agents,
            required_capabilities=required_capabilities,
            potential_tools=potential_tools,
            design_intents=design_intents,
            confidence=confidence,
        )

        self.state.set_agent(self.name)
        self.state.set_action("project_classification")

        return classification

    @staticmethod
    def _estimate_complexity(
        categories: List[str],
        assessment: Optional[RequirementsAssessment],
    ) -> str:
        """Estimate complexity from detected capabilities and requirements."""

        category_count = len(categories)

        missing_count = 0
        if assessment is not None:
            missing_count = len(assessment.missing_information)

        if category_count >= 4 or missing_count >= 8:
            return "high"

        if category_count >= 2 or missing_count >= 5:
            return "medium"

        return "low"

    @staticmethod
    def _estimate_confidence(
        text: str,
        categories: List[str],
    ) -> float:
        """Return a simple transparent confidence estimate."""

        if categories == ["general_automation"]:
            return 0.25

        word_count = len(text.split())

        if word_count >= 30:
            return 0.85

        if word_count >= 15:
            return 0.70

        return 0.55


classifier_agent = ClassifierAgent()
