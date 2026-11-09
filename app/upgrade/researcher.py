"""Capability research and discovery layer for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.upgrade.research_provider import (
    CapabilityResearchEvidence,
    CapabilityResearchProvider,
    build_default_research_provider,
)


@dataclass
class CapabilityResearchRequest:
    """Request to investigate a missing automation capability."""

    capability: str
    project_context: str = ""
    required_functions: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    research_evidence: Optional[CapabilityResearchEvidence] = None


@dataclass
class CapabilityDiscovery:
    """One possible solution discovered for a capability."""

    name: str
    solution_type: str
    description: str
    capabilities: List[str] = field(default_factory=list)
    integration_methods: List[str] = field(default_factory=list)
    security_considerations: List[str] = field(default_factory=list)
    implementation_complexity: str = "unknown"
    requires_external_service: bool = False

    # Research metadata is untrusted until independently verified.
    provenance_verified: bool = False
    security_metadata_verified: bool = False
    integration_method_verified: bool = False
    provider_identity_verified: bool = False
    verification_notes: List[str] = field(default_factory=list)


@dataclass
class CapabilityResearchResult:
    """Structured result of a capability research operation."""

    capability: str
    discoveries: List[CapabilityDiscovery] = field(default_factory=list)
    research_questions: List[str] = field(default_factory=list)
    recommendations: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    complete: bool = False
    evidence: Optional[CapabilityResearchEvidence] = None


class CapabilityResearcher:
    """Research possible solutions for capabilities missing from Auto Engine."""

    name = "capability_researcher"

    def __init__(
        self,
        provider: Optional[CapabilityResearchProvider] = None,
    ) -> None:
        self.provider = (
            provider if provider is not None else build_default_research_provider()
        )

    def research(
        self,
        request: CapabilityResearchRequest,
    ) -> CapabilityResearchResult:
        """Create a structured capability discovery result."""

        capability = request.capability.strip().lower()

        if not capability:
            raise ValueError("Capability cannot be empty.")

        research_questions = [
            f"What tools or services can provide {capability}?",
            f"Which APIs or integration methods support {capability}?",
            f"What authentication does {capability} require?",
            f"What permissions are required?",
            f"What security and privacy risks exist?",
            f"Can the capability be implemented internally or through an external service?",
            f"What are the reliability, cost, and maintenance considerations?",
        ]

        discoveries = self._generate_initial_discoveries(
            capability=capability,
            request=request,
        )

        evidence = None
        research_complete = False
        if self.provider is not None:
            query_context = [
                capability,
                *(f"Required function: {item}" for item in request.required_functions),
                *(f"Constraint: {item}" for item in request.constraints),
            ]
            if request.project_context.strip():
                query_context.append(
                    f"Project context: {request.project_context.strip()}"
                )
            research_queries = [
                " ".join([*query_context, question])
                for question in research_questions
            ]
            try:
                research_many = getattr(self.provider, "research_many", None)
                if callable(research_many):
                    evidence = research_many(research_queries)
                else:
                    evidence = self.provider.research(" ".join(research_queries))
                research_complete = bool(evidence.sources) and not evidence.unresolved_questions
                if evidence.unresolved_questions:
                    warnings.append(
                        f"Live research left {len(evidence.unresolved_questions)} "
                        "question(s) unresolved."
                    )
            except Exception as exc:
                # Provider failures are visible and fail closed; no synthetic
                # documentation or verification is manufactured as fallback.
                warnings = [f"Live research provider failed: {type(exc).__name__}."]
            else:
                warnings = []
        else:
            warnings = [
                "No live documentation research provider is configured; "
                "candidate descriptions are unverified discovery hints only."
            ]

        request.research_evidence = evidence

        recommendations = []

        if discoveries:
            recommendations.append(
                "Evaluate discovered solutions before adding any capability."
            )

        recommendations.append(
            "Prefer official APIs and documented integration methods."
        )

        recommendations.append(
            "Use the least-privileged authentication available."
        )

        recommendations.append(
            "Do not install or execute untrusted code automatically."
        )

        warnings.extend([
            "Research results are proposals, not approved tools.",
            "External credentials must be supplied securely.",
            "Provider-specific requirements must be verified before implementation.",
        ])

        return CapabilityResearchResult(
            capability=capability,
            discoveries=discoveries,
            research_questions=research_questions,
            recommendations=recommendations,
            warnings=warnings,
            complete=research_complete,
            evidence=evidence,
        )

    @staticmethod
    def _generate_initial_discoveries(
        capability: str,
        request: CapabilityResearchRequest,
    ) -> List[CapabilityDiscovery]:
        """Generate safe, platform-aware capability discovery proposals.

        This method intentionally does not contact external services, authenticate
        accounts, install packages, or execute downloaded code. It describes
        candidate integration paths that can be researched and validated later.
        """

        discoveries: List[CapabilityDiscovery] = []

        # ---------------------------------------------------------------
        # Generic external API candidate
        # ---------------------------------------------------------------
        discoveries.append(
            CapabilityDiscovery(
                name=f"{capability}_api_provider",
                solution_type="external_api",
                description=(
                    f"An external API provider capable of supplying "
                    f"{capability}."
                ),
                capabilities=[capability],
                integration_methods=[
                    "HTTP API",
                    "OAuth/API key",
                    "Webhook",
                ],
                security_considerations=[
                    "Verify provider identity.",
                    "Use HTTPS.",
                    "Store credentials securely.",
                    "Apply least-privilege permissions.",
                ],
                implementation_complexity="medium",
                requires_external_service=True,
            )
        )

        # ---------------------------------------------------------------
        # Platform-aware design integrations
        # ---------------------------------------------------------------
        platform_discoveries = {
            "figma_automation": CapabilityDiscovery(
                name="figma_official_integration",
                solution_type="external_platform",
                description=(
                    "Figma workspace integration using supported Figma "
                    "platform capabilities such as its API, OAuth, plugins, "
                    "webhooks, and other authorized integration mechanisms."
                ),
                capabilities=[
                    "figma_automation",
                    "ui_ux_design",
                ],
                integration_methods=[
                    "Figma REST API",
                    "OAuth 2.0",
                    "Figma plugin",
                    "Webhooks",
                    "Authorized workspace integration",
                ],
                security_considerations=[
                    "Use official Figma authentication mechanisms.",
                    "Request only the minimum required scopes.",
                    "Never expose OAuth tokens to clients.",
                    "Store tokens securely.",
                    "Verify workspace and file permissions before modification.",
                    "Do not assume every design operation is available through the API.",
                ],
                implementation_complexity="medium",
                requires_external_service=True,
            ),
            "coohom_automation": CapabilityDiscovery(
                name="coohom_official_integration",
                solution_type="external_platform",
                description=(
                    "Coohom-based interior and 3D design integration using "
                    "supported Open API, SSO, project, export, or plugin "
                    "capabilities where available."
                ),
                capabilities=[
                    "coohom_automation",
                    "interior_design",
                    "3d_visualization",
                ],
                integration_methods=[
                    "Coohom Open API",
                    "SSO",
                    "Project API",
                    "Supported project import/export",
                    "Authorized Coohom integration/plugin",
                ],
                security_considerations=[
                    "Use authorized Coohom credentials only.",
                    "Protect API credentials and session information.",
                    "Use least-privilege permissions where supported.",
                    "Verify project ownership and workspace permissions.",
                    "Confirm which design operations are actually exposed by the provider.",
                    "Do not rely on undocumented endpoints.",
                ],
                implementation_complexity="high",
                requires_external_service=True,
            ),
            "cad_design": CapabilityDiscovery(
                name="autodesk_cad_platform",
                solution_type="external_platform",
                description=(
                    "Professional CAD, BIM, architectural, and technical-design "
                    "automation through validated platforms such as AutoCAD, "
                    "Revit, SketchUp, 3ds Max, and supported Autodesk services "
                    "where technically appropriate."
                ),
                capabilities=[
                    "cad_design",
                    "3d_visualization",
                ],
                integration_methods=[
                    "Autodesk Platform Services",
                    "AutoCAD APIs",
                    "Revit APIs",
                    "Application add-ins",
                    "Supported scripts/automation",
                    "File import/export",
                ],
                security_considerations=[
                    "Use official Autodesk authentication and APIs.",
                    "Protect Autodesk credentials and tokens.",
                    "Validate generated CAD/model files before delivery.",
                    "Restrict filesystem and project access.",
                    "Do not execute untrusted CAD scripts automatically.",
                    "Verify compatibility with the target CAD application/version.",
                ],
                implementation_complexity="high",
                requires_external_service=True,
            ),
            "3d_visualization": CapabilityDiscovery(
                name="professional_3d_design_platform",
                solution_type="external_platform",
                description=(
                    "Professional 3D design and visualization workflow using "
                    "project-appropriate validated platforms such as Coohom, "
                    "SketchUp, 3ds Max, Blender, Lumion, Enscape, D5 Render, "
                    "Twinmotion, Autodesk products, or another validated "
                    "professional 3D tool."
                ),
                capabilities=[
                    "3d_visualization",
                ],
                integration_methods=[
                    "Official API",
                    "Plugin/add-on",
                    "Supported scripting",
                    "Project/file import/export",
                    "Render pipeline",
                ],
                security_considerations=[
                    "Use trusted software and official integrations.",
                    "Validate generated project files and assets.",
                    "Restrict filesystem access for automated rendering.",
                    "Do not execute untrusted scene scripts.",
                    "Verify licensing and account permissions.",
                ],
                implementation_complexity="high",
                requires_external_service=True,
            ),
            "interior_design": CapabilityDiscovery(
                name="professional_interior_design_platform",
                solution_type="external_platform",
                description=(
                    "Professional interior-design workflow using validated "
                    "design, BIM, CAD, 3D modelling, and visualization platforms "
                    "such as Coohom, SketchUp, Revit, AutoCAD, or other "
                    "project-appropriate professional tools."
                ),
                capabilities=[
                    "interior_design",
                    "space_planning",
                    "3d_visualization",
                    "cad_design",
                ],
                integration_methods=[
                    "Official API",
                    "Platform integration",
                    "Autodesk Platform Services",
                    "Coohom Open API / supported SDK capabilities",
                    "SketchUp API / extension / SDK capabilities",
                    "Revit API / supported automation",
                    "AutoCAD APIs / supported automation",
                    "Project/model import and export",
                    "Plugin or add-in",
                    "Supported scripting",
                    "Supported browser/application automation",
                ],
                security_considerations=[
                    "Use authorized design accounts.",
                    "Protect credentials and project information.",
                    "Verify project permissions.",
                    "Prefer official APIs and plugins over browser automation.",
                    "Use browser automation only where explicitly permitted.",
                ],
                implementation_complexity="high",
                requires_external_service=True,
            ),
            "ui_ux_design": CapabilityDiscovery(
                name="professional_ui_ux_platform",
                solution_type="external_platform",
                description=(
                    "Professional UI/UX design workflow using Figma or "
                    "another validated design platform."
                ),
                capabilities=[
                    "ui_ux_design",
                ],
                integration_methods=[
                    "Design-platform API",
                    "OAuth",
                    "Plugin",
                    "MCP/integration layer where officially supported",
                    "Import/export",
                ],
                security_considerations=[
                    "Use authorized design workspaces.",
                    "Protect OAuth tokens and API credentials.",
                    "Apply least-privilege permissions.",
                    "Validate generated designs before client delivery.",
                    "Do not assume unsupported design operations are automatable.",
                ],
                implementation_complexity="medium",
                requires_external_service=True,
            ),
        }

        if capability in platform_discoveries:
            discoveries.append(platform_discoveries[capability])

        # ---------------------------------------------------------------
        # Generic internal implementation candidate
        # ---------------------------------------------------------------
        discoveries.append(
            CapabilityDiscovery(
                name=f"{capability}_internal_implementation",
                solution_type="internal",
                description=(
                    f"An internally implemented component providing "
                    f"{capability}, where technically practical."
                ),
                capabilities=[capability],
                integration_methods=[
                    "Internal Python component",
                    "Existing Auto Engine tool interface",
                ],
                security_considerations=[
                    "Review source code.",
                    "Limit filesystem and network access.",
                    "Add automated tests.",
                    "Require approval before production activation.",
                ],
                implementation_complexity="high",
                requires_external_service=False,
            )
        )

        return discoveries


capability_researcher = CapabilityResearcher()
