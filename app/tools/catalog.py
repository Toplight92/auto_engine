"""Foundational capability and tool catalog for Auto Engine."""

from __future__ import annotations

from app.tools.registry import ToolDefinition, ToolRegistry


FOUNDATIONAL_TOOLS = [
    ToolDefinition(
        name="llm",
        description="Large language model reasoning, generation, classification, and analysis.",
        category="ai",
        capabilities=["llm", "ai", "reasoning", "text_generation"],
        protected=True,
    ),
    ToolDefinition(
        name="prompt_engineering",
        description="Create, optimize, evaluate, and manage AI prompts.",
        category="automation",
        capabilities=[
            "prompt_engineering",
            "prompt_design",
            "prompt_optimization",
            "prompt_evaluation",
        ],
        protected=True,
    ),
    ToolDefinition(
        name="http_api",
        description="Communicate with external services through HTTP APIs.",
        category="integration",
        capabilities=["http_api", "api_integration"],
        protected=True,
        requires_approval=True,
    ),
    ToolDefinition(
        name="webhook",
        description="Receive and process event-driven webhook requests.",
        category="integration",
        capabilities=["webhook"],
        protected=True,
        metadata={"execution_status":"local_only","backend":"local_validator","production_ready":"false","integration_gap":"No inbound network listener or provider subscription."},
    ),
    ToolDefinition(
        name="database",
        description="Read and write allowlisted PostgreSQL tables using bounded, parameterized operations.",
        category="data",
        capabilities=["database"],
        protected=True,
        metadata={"execution_status": "provider_unconfigured", "backend": "postgresql", "production_ready": "false", "integration_gap": "PostgreSQL runtime configuration and successful connection verification required."},
        requires_approval=True,
    ),
    ToolDefinition(
        name="crm",
        description="Work with customer, contact, lead, and sales-management systems.",
        category="business",
        capabilities=["crm"],
        protected=True,
        metadata={"execution_status": "provider_unconfigured", "backend": "hubspot", "production_ready": "false", "integration_gap": "HubSpot private-app token and successful connection verification required."},
        requires_approval=True,
    ),
    ToolDefinition(
        name="messaging",
        description="Send approved SMS and WhatsApp messages through a configured Twilio account.",
        category="communication",
        capabilities=["messaging"],
        protected=True,
        metadata={"execution_status": "provider_unconfigured", "backend": "twilio", "production_ready": "false", "integration_gap": "Twilio credentials and successful account verification required."},
        requires_approval=True,
    ),
    ToolDefinition(
        name="document_processor",
        description="Create, read, extract, transform, and process business documents.",
        category="documents",
        capabilities=["document_processor", "document_automation"],
        protected=True,
        metadata={"execution_status":"local_native","backend":"local","production_ready":"true"},
    ),
    ToolDefinition(
        name="workflow_engine",
        description="Execute conditional, sequential, branching, and event-driven workflows.",
        category="automation",
        capabilities=["workflow_engine", "workflow_automation"],
        protected=True,
        metadata={"execution_status": "local_native", "backend": "controlled_registered_tools", "production_ready": "true"},
    ),
    ToolDefinition(
        name="browser_automation",
        description="Automate browser-based websites and web application interactions.",
        category="automation",
        capabilities=["browser_automation", "web_automation"],
        protected=True,
        requires_approval=True,
    ),
    ToolDefinition(
        name="file_manager",
        description="Create, read, transform, organize, and manage project files.",
        category="files",
        capabilities=["file_management", "file_handling"],
        protected=True,
        metadata={"execution_status":"local_native","backend":"local_project_filesystem","production_ready":"true"},
        requires_approval=True,
    ),
    ToolDefinition(
        name="email",
        description="Prepare emails locally and send through a configured SMTP provider.",
        category="communication",
        capabilities=["email"],
        protected=True,
        metadata={"execution_status": "provider_unconfigured", "backend": "smtp", "production_ready": "false"},
        requires_approval=True,
    ),
    ToolDefinition(
        name="scheduler",
        description="Persist and execute delayed or recurring registered-tool actions through the controlled executor.",
        category="automation",
        capabilities=["scheduling"],
        protected=True,
        metadata={"execution_status":"local_native","backend":"sqlite_persistent_worker","production_ready":"true"},
        requires_approval=True,
    ),
    ToolDefinition(
        name="authentication",
        description="Handle supported authentication and authorization mechanisms.",
        category="security",
        capabilities=["authentication", "authorization"],
        protected=True,
        metadata={"execution_status":"local_only","backend":"local_auth_validator","production_ready":"false","integration_gap":"No external identity provider or SSO adapter is configured."},
    ),
    ToolDefinition(
        name="data_transformer",
        description="Transform, normalize, validate, map, and restructure data.",
        category="data",
        capabilities=["data_transformation"],
        protected=True,
        metadata={"execution_status":"local_native","backend":"local","production_ready":"true"},
    ),
    ToolDefinition(
        name="data_analysis",
        description="Analyze structured data, calculate statistics and KPIs, identify trends and outliers, and produce analytical results.",
        category="data",
        capabilities=["data_analysis", "analytics", "statistics", "kpi_analysis"],
        protected=True,
        metadata={"execution_status": "local_native", "backend": "local_python", "production_ready": "true"},
    ),
]


def register_foundational_tools(
    registry: ToolRegistry,
) -> list[ToolDefinition]:
    """Register the foundational catalog into a tool registry."""

    registered = []

    for tool in FOUNDATIONAL_TOOLS:
        registered.append(registry.register(tool))

    return registered
