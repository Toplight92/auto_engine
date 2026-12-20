"""Central coordinator for the Auto Engine pipeline.

This module coordinates the specialist agents incrementally.
External providers and production execution remain separated from
the core orchestration layer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.models import ClientRequest, Project
from app.core.state import EngineState, engine_state
from app.memory.project_memory import ProjectMemory
from app.core.production_gate import ProductionReadinessGate
from app.core.lifecycle import ProjectLifecycle
from app.core.deployment_authorization import DeploymentAuthorizationGate
from app.core.deployment import DeploymentExecutor
from app.core.deployment_target import DeploymentTarget
from app.core.railway_deployment import DeploymentExecutionApproval
from app.core.implementation import ImplementationEngine
from app.core.execution_planner import ExecutionPlanner
from app.core.data_analysis_planner import DataAnalysisPlanner
from app.core.data_analysis_executor import DataAnalysisExecutor
from app.core.data_ingestion import load_csv_records, load_json_records, load_xlsx_records
from app.core.analytics.reporting import build_analysis_report, export_analysis_report
from app.core.llm_reasoning import LLMReasoning
from app.core.deployment_audit import DeploymentAudit
from app.core.client_runtime import build_client_runtime_manifest
from app.core.client_handover import ClientHandoverEvidence, ClientHandoverManager
from app.core.client_independence import ClientIndependenceVerifier
from app.core.external_independence_report import ExternalIndependenceReportImporter
from app.core.client_maintenance import (
    ClientMaintenanceManager,
    MaintenanceAuthorization,
    MaintenanceChangeEvidence,
    MaintenanceClosureEvidence,
)
from app.core.client_runtime_package import (
    build_client_runtime_package,
    write_client_runtime_package,
)
from app.core.client_task_contract import compile_client_task_contract
from app.core.client_artifact_export import (
    build_client_artifact_package,
    write_client_artifact_package,
)
from app.core.service_execution import (
    ClientDeliveryPreferences,
    ServiceExecutionEvidence,
)
from app.core.provider_connections import (
    ProviderAdapterProfile,
    ProviderConnection,
    ProviderConnectionRegistry,
    ProviderExecutionResolution,
)
from app.client.copilot import ClientCopilot
from app.upgrade.capability_audit import CapabilityAuditor
from app.upgrade.coordinator import UpgradeCoordinator
from app.upgrade.objective_analyzer import ObjectiveCapabilityAnalyzer

from app.agents.intake import IntakeAgent
from app.agents.requirements import RequirementsAgent
from app.agents.classifier import ClassifierAgent
from app.agents.architect import ArchitectAgent
from app.agents.workflow_engineer import WorkflowEngineerAgent
from app.agents.integration_engineer import IntegrationEngineerAgent
from app.agents.qa_engineer import QAEngineerAgent
from app.agents.documentation import DocumentationAgent
from app.agents.delivery import DeliveryAgent
from app.agents.design_specification import UIDesignSpecificationAgent
from app.agents.design_artifact import UIDesignArtifactAgent
from app.agents.design_qa import UIDesignQAAgent
from app.agents.design_documentation import UIDesignDocumentationAgent
from app.agents.design_delivery import UIDesignDeliveryAgent
from app.agents.marketing_specification import MarketingSpecificationAgent
from app.agents.marketing_qa import MarketingQAAgent
from app.agents.marketing_documentation import MarketingDocumentationAgent
from app.agents.marketing_delivery import MarketingDeliveryAgent
from app.agents.interior_specification import InteriorDesignSpecificationAgent
from app.agents.interior_qa import InteriorDesignQAAgent
from app.agents.interior_documentation import InteriorDesignDocumentationAgent
from app.agents.interior_delivery import InteriorDesignDeliveryAgent
from app.tools.selector import ToolSelector, ToolSelectionResult


@dataclass
class PipelineResult:
    """Result returned by an orchestrator operation."""

    success: bool
    stage: str
    message: str
    project_id: Optional[str] = None
    data: Dict[str, Any] = field(default_factory=dict)
    project_code: Optional[str] = None


class Orchestrator:
    """Coordinate the Auto Engine project lifecycle."""

    PIPELINE_STAGES = (
        "intake",
        "requirements",
        "classification",
        "capability_upgrade",
        "architecture",
        "implementation",
        "qa",
        "documentation",
        "client_update",
        "delivery",
    )

    def __init__(
        self,
        state: Optional[EngineState] = None,
        project_memory: Optional[ProjectMemory] = None,
        llm_reasoning: Optional[LLMReasoning] = None,
        deployment_executor: Optional[DeploymentExecutor] = None,
        independence_probe_adapter: Optional[Any] = None,
        provider_connection_registry: Optional[ProviderConnectionRegistry] = None,
    ) -> None:
        self.state = state or engine_state
        self.project_memory = project_memory or ProjectMemory()
        self.provider_connection_registry = (
            provider_connection_registry or ProviderConnectionRegistry()
        )
        # Backup automation is opt-in and must be wired to the host runtime's
        # real writer pause/resume controls before it can be started.
        self.backup_automation = None

        self.intake_agent = IntakeAgent(state=self.state)
        self.requirements_agent = RequirementsAgent(state=self.state)
        self.classifier_agent = ClassifierAgent(state=self.state)
        self.capability_auditor = CapabilityAuditor()
        self.objective_capability_analyzer = ObjectiveCapabilityAnalyzer()
        self.tool_selector = ToolSelector()
        self.llm_reasoning = llm_reasoning or LLMReasoning()
        self.upgrade_coordinator = UpgradeCoordinator(
            reasoner=self.llm_reasoning,
        )
        self.architect_agent = ArchitectAgent(state=self.state)
        self.workflow_agent = WorkflowEngineerAgent(state=self.state)
        self.integration_agent = IntegrationEngineerAgent(state=self.state)
        self.qa_agent = QAEngineerAgent(state=self.state)
        self.design_qa_agent = UIDesignQAAgent()
        self.design_documentation_agent = UIDesignDocumentationAgent()
        self.design_delivery_agent = UIDesignDeliveryAgent()

        self.marketing_specification_agent = MarketingSpecificationAgent()
        self.marketing_qa_agent = MarketingQAAgent()
        self.marketing_documentation_agent = MarketingDocumentationAgent()
        self.marketing_delivery_agent = MarketingDeliveryAgent()
        self.interior_specification_agent = InteriorDesignSpecificationAgent()
        self.interior_qa_agent = InteriorDesignQAAgent()
        self.interior_documentation_agent = InteriorDesignDocumentationAgent()
        self.interior_delivery_agent = InteriorDesignDeliveryAgent()

        self.documentation_agent = DocumentationAgent(state=self.state)
        self.client_copilot = ClientCopilot(state=self.state)
        self.production_gate = ProductionReadinessGate(state=self.state)
        self.lifecycle = ProjectLifecycle(state=self.state, project_memory=self.project_memory)
        self.deployment_authorization_gate = DeploymentAuthorizationGate(state=self.state)
        # Keep dry-run as the default; production requires an explicitly
        # configured executor with a provider adapter and client approval.
        self.deployment_executor = deployment_executor or DeploymentExecutor(
            state=self.state,
            dry_run=True,
        )
        self.execution_planner = ExecutionPlanner(state=self.state)
        self.implementation_engine = ImplementationEngine(
            state=self.state,
            project_memory=self.project_memory,
        )
        self.data_analysis_planner = DataAnalysisPlanner()
        self.data_analysis_executor = DataAnalysisExecutor(
            executor=self.implementation_engine.tool_executor,
        )
        self.deployment_audit = DeploymentAudit(
            state=self.state,
            project_memory=self.project_memory,
        )
        self.client_handover_manager = ClientHandoverManager(
            project_memory=self.project_memory,
        )
        # Production independence evidence must be generated by a separate
        # verifier after this Auto Engine process has stopped. The in-process
        # adapter is retained only for isolated tests/development, never as
        # production proof.
        self.client_independence_verifier = (
            ClientIndependenceVerifier(
                adapter=independence_probe_adapter,
                project_memory=self.project_memory,
            )
            if independence_probe_adapter is not None
            else None
        )
        self.external_independence_report_importer = ExternalIndependenceReportImporter(
            project_memory=self.project_memory,
        )
        self.client_maintenance_manager = ClientMaintenanceManager(
            project_memory=self.project_memory,
        )
        self.delivery_agent = DeliveryAgent(state=self.state)
        self.design_specification_agent = UIDesignSpecificationAgent()
        self.design_artifact_agent = UIDesignArtifactAgent()

    def initialize_project(self, project: Project) -> PipelineResult:
        """Register a project as the active project."""

        self.state.set_project(project)
        self.client_copilot.record_stage_update(project)
        self.project_memory.save_project(project)
        self.state.set_action("project_initialized")

        return PipelineResult(
            success=True,
            stage="intake",
            message="Project initialized successfully.",
            project_id=project.project_id,
            project_code=project.project_code,
            data={"project_name": project.title},
        )

    def recover_project(
        self,
        project_id: str,
    ) -> Optional[Project]:
        """Recover a persisted project into the active runtime state."""

        project = self.project_memory.load_project_object(project_id)

        if project is None:
            self.state.set_error(
                f"Persisted project not found: {project_id}"
            )
            return None

        self.state.clear_error()
        self.state.set_project(project)
        self.state.set_action("project_recovered")

        return project

    def approve_client_workflow(
        self,
        project_id: str,
        *,
        approved_by: str,
        approval_reference: str,
    ) -> PipelineResult:
        """Record a custodian-attested client workflow approval and compile its task contract.

        approval_reference must identify the client's approval evidence held
        outside Auto Engine. This method records the reference; it does not
        cryptographically verify an external signature.
        """
        if not isinstance(approved_by, str) or not approved_by.strip() or len(approved_by.strip()) > 120:
            raise ValueError("A valid workflow approver identity is required.")
        if not isinstance(approval_reference, str) or not approval_reference.strip() or len(approval_reference.strip()) > 256:
            raise ValueError("A client workflow approval reference is required.")

        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        if not project.project_code:
            raise ValueError("A permanent project code is required before workflow approval.")

        workflow = project.workflow
        workflow_json = json.dumps(
            workflow,
            ensure_ascii=False,
            sort_keys=True,
            default=lambda value: vars(value) if hasattr(value, "__dict__") else str(value),
        )
        workflow_sha256 = hashlib.sha256(workflow_json.encode("utf-8")).hexdigest()
        contract = compile_client_task_contract(
            project_id=project.project_id,
            project_code=project.project_code,
            workflow=workflow,
            approved=True,
        )

        approval_record = {
            "type": "client_workflow_approval",
            "approved_by": approved_by.strip(),
            "approval_reference": approval_reference.strip(),
            "project_code": project.project_code,
            "workflow_sha256": workflow_sha256,
            "approved_at": datetime.now(timezone.utc).isoformat(),
        }
        project.approvals.append(approval_record)
        project.agent_outputs["client_workflow_approval"] = approval_record
        project.agent_outputs["client_task_contract"] = contract

        classification = project.agent_outputs.get("classification")
        if isinstance(classification, dict):
            required_capabilities = classification.get("required_capabilities", [])
        else:
            required_capabilities = getattr(classification, "required_capabilities", [])
        workflow_trigger = (
            workflow.get("trigger", "")
            if isinstance(workflow, dict)
            else getattr(workflow, "trigger", "")
        )
        runtime_manifest = build_client_runtime_manifest(
            project_id=project.project_id,
            project_code=project.project_code,
            client_name=project.client_name,
            required_capabilities=required_capabilities or [],
            integrations=project.integrations,
            workflow_trigger=workflow_trigger,
        )
        project.agent_outputs["client_runtime_manifest"] = runtime_manifest

        if contract["contract_status"] == "ready":
            runtime_package = build_client_runtime_package(
                runtime_manifest,
                task_contract=contract,
            )
            runtime_version = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            runtime_package_export = write_client_runtime_package(
                runtime_package,
                Path(
                    os.environ.get(
                        "AUTO_ENGINE_RUNTIME_ROOT",
                        str(self.project_memory.base_dir / "client-runtime-scaffolds"),
                    )
                )
                / runtime_package["project_namespace"]
                / f"runtime-{runtime_version}",
                write_coordinator=self.project_memory.write_coordinator,
            )
            package_status = "exported_scaffold_execution_disabled"
        else:
            runtime_package = None
            runtime_package_export = None
            package_status = "blocked_incomplete_task_contract"
        project.agent_outputs["client_runtime_package"] = runtime_package
        project.agent_outputs["client_runtime_package_export"] = runtime_package_export
        project.agent_outputs["client_runtime_package_status"] = package_status

        self.project_memory.save_project(project)
        self.state.set_project(project)
        task_count = len(contract["task_definitions"])
        message = (
            "Client workflow approval recorded and the declarative runtime task contract is ready."
            if contract["contract_status"] == "ready"
            else "Client workflow approval recorded, but the task contract is incomplete; unmapped steps must be explicitly mapped before a runtime package can be generated."
        )
        return PipelineResult(
            success=True,
            stage=project.current_stage,
            message=message,
            project_id=project.project_id,
            project_code=project.project_code,
            data={
                "contract_status": contract["contract_status"],
                "task_count": task_count,
                "unmapped_workflow_steps": list(contract["unmapped_workflow_steps"]),
                "runtime_package_status": package_status,
                "workflow_sha256": workflow_sha256,
            },
        )

    def list_project_versions(
        self,
        project_reference: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[Dict[str, Any]]:
        """List the saved, immutable versions of a project."""
        return self.project_memory.list_project_versions(
            project_reference,
            limit=limit,
            offset=offset,
        )

    def retrieve_project_version(
        self,
        project_reference: str,
        version_number: int,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve a historical snapshot after checksum and identity validation."""
        return self.project_memory.get_project_version(
            project_reference,
            version_number,
        )

    def search_project_archive(
        self,
        query: str = "",
        *,
        client_name: Optional[str] = None,
        lifecycle_status: Optional[str] = None,
        archive_status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Dict[str, Any]]:
        """Search project codes, names, clients, and archive status."""
        return self.project_memory.search_projects(
            query,
            client_name=client_name,
            lifecycle_status=lifecycle_status,
            archive_status=archive_status,
            limit=limit,
            offset=offset,
        )

    def retrieve_archived_project(self, project_reference: str) -> PipelineResult:
        """Read a project by permanent code without starting maintenance."""
        project = self.project_memory.load_project_object(project_reference)
        if project is None:
            return PipelineResult(
                success=False,
                stage="archive_lookup",
                message=f"No archived project was found for: {project_reference}",
            )
        history = self.project_memory.get_history(project.project_id)
        registry_record = self.project_memory.get_project_registry_record(
            project.project_id
        )
        return PipelineResult(
            success=True,
            stage="archive_lookup",
            message="Project record and history retrieved. No maintenance access was opened.",
            project_id=project.project_id,
            project_code=project.project_code,
            data={
                "project_code": project.project_code,
                "project_name": project.title,
                "project": project,
                "registry": registry_record,
                "history": history,
                "maintenance_authorization_required": True,
            },
        )


    def rename_project(self, project_reference: str, project_name: str) -> Dict[str, Any]:
        """Update the searchable project name while preserving its project code."""
        record = self.project_memory.rename_project(project_reference, project_name)
        if record is None:
            raise ValueError(f"Project not found: {project_reference}")
        return record

    def archive_completed_project(self, project_reference: str) -> Dict[str, Any]:
        """Archive only a project that has completed client handover."""
        project = self.project_memory.load_project_object(project_reference)
        if project is None:
            raise ValueError(f"Project not found: {project_reference}")
        if project.status not in {"handed_over", "independence_verified"}:
            raise ValueError(
                "Only projects that have completed client handover can be archived."
            )
        record = self.project_memory.archive_project(project.project_id)
        if record is None:
            raise ValueError("Project registry record is unavailable.")
        return record

    def set_stage(self, stage: str) -> PipelineResult:
        """Move the active project to a valid pipeline stage."""

        if stage not in self.PIPELINE_STAGES:
            return PipelineResult(
                success=False,
                stage=stage,
                message=f"Unknown pipeline stage: {stage}",
            )

        project = self.state.get_project()

        if project is None:
            return PipelineResult(
                success=False,
                stage=stage,
                message="No active project is initialized.",
            )

        project.current_stage = stage
        self.client_copilot.record_stage_update(project)
        self.state.set_action(f"stage_changed:{stage}")
        self.project_memory.save_project(project)

        return PipelineResult(
            success=True,
            stage=stage,
            message=f"Project moved to stage: {stage}.",
            project_id=project.project_id,
            project_code=project.project_code,
        )

    def resume_engineering_pipeline(
        self,
        project_id: str,
    ) -> PipelineResult:
        """Resume a blocked project using its original client request."""

        project = self.recover_project(project_id)
        if project is None:
            return PipelineResult(
                success=False,
                stage="recovery",
                message=f"Unable to recover project: {project_id}",
                project_id=project_id,
            )

        if project.current_stage != "capability_upgrade":
            return PipelineResult(
                success=False,
                stage=project.current_stage,
                message=(
                    "Project is not awaiting capability recovery; "
                    "resume is allowed only from capability_upgrade."
                ),
                project_id=project_id,
            )

        metadata = project.agent_outputs.get("request_metadata", {})
        raw_request = metadata.get("raw_request") or project.description
        if not isinstance(raw_request, str) or not raw_request.strip():
            return PipelineResult(
                success=False,
                stage="recovery",
                message="Original client request is missing from project storage.",
                project_id=project_id,
            )

        request = ClientRequest(
            raw_request=raw_request,
            client_name=metadata.get("client_name") or project.client_name,
            source=metadata.get("source"),
            submitted_at=metadata.get("submitted_at") or project.created_at,
            provider_account_owner=metadata.get("provider_account_owner"),
        )

        return self.run_engineering_pipeline(
            request,
            existing_project=project,
        )

    def run_engineering_pipeline(
        self,
        request: ClientRequest,
        *,
        existing_project: Optional[Project] = None,
        workflow_approvals: Optional[Dict[str, Any]] = None,
        execute_workflows: bool = False,
        deployment_target: Optional[DeploymentTarget] = None,
        deployment_execution_approval: Optional[DeploymentExecutionApproval] = None,
    ) -> PipelineResult:
        """Run the current planning and engineering pipeline.

        This method coordinates the specialist agents but does not perform
        real external production actions.
        """

        is_resuming = existing_project is not None

        if is_resuming:
            project = existing_project
            project_id = project.project_id
        else:
            project_id = (
                f"AUTO-{request.submitted_at.replace(':', '').replace('-', '').replace('+00:00', '')}"
            )
            project = Project(
                project_id=project_id,
                title=(request.raw_request.strip().splitlines()[0][:120] if request.raw_request.strip() else "Untitled project"),
                client_name=request.client_name or "Unknown Client",
                description=request.raw_request,
                current_stage="intake",
                status="active",
            )
            project.agent_outputs["request_metadata"] = {
                "raw_request": request.raw_request,
                "client_name": request.client_name,
                "source": request.source,
                "submitted_at": request.submitted_at,
                "provider_account_owner": request.provider_account_owner,
            }

        initialized = self.initialize_project(project)

        if not initialized.success:
            return initialized

        service_execution_pending = False
        try:
            if not is_resuming:
                request = self.intake_agent.process(
                    client_name=request.client_name,
                    source=request.source,
                    description=request.raw_request,
                    data=request.data,
                    data_content=request.data_content,
                    data_format=request.data_format,
                    provider_account_owner=request.provider_account_owner,
                )

            if request.data is None and request.data_content is not None:
                data_format = (request.data_format or "").strip().lower()
                try:
                    if data_format == "csv":
                        request.data = load_csv_records(request.data_content)
                    elif data_format == "json":
                        request.data = load_json_records(request.data_content)
                    elif data_format == "xlsx":
                        request.data = load_xlsx_records(request.data_content)
                    else:
                        raise ValueError(
                            "data_format must be explicitly set to 'csv' or 'json'."
                        )
                except ValueError as exc:
                    self.set_stage("intake")
                    self.project_memory.save_project(project)
                    return PipelineResult(
                        success=False,
                        stage="intake",
                        message=f"Dataset could not be imported: {exc}",
                        project_id=project.project_id,
                        project_code=project.project_code,
                        data={"invalid_dataset": True},
                    )

                # Raw upload bytes/text are not retained in project state.
                request.data_content = None

            self.set_stage("requirements")
            assessment = self.requirements_agent.analyze(request)

            self.set_stage("classification")
            classification = self.classifier_agent.classify(
                request,
                assessment,
            )

            # -----------------------------------------------------------
            # Domain requirements enrichment
            #
            # Classification identifies the domain first. The requirements
            # assessment is then enriched with domain-specific questions
            # before architecture and capability planning.
            # -----------------------------------------------------------
            assessment = self.requirements_agent.enrich_for_classification(
                assessment,
                classification.categories,
                classification.design_intents,
                provider_account_owner=request.provider_account_owner,
            )

            # Provider-backed specialist work must not proceed until the client
            # explicitly selects which account owns the external workspace.
            # Other discovery questions remain available to the Custodian and
            # do not block unrelated engineering work at this boundary.
            if "provider_account_owner" in assessment.missing_information:
                project.agent_outputs.update({
                    "request_metadata": project.agent_outputs.get("request_metadata", {}),
                    "classification": classification,
                    "requirements_assessment": assessment,
                })
                self.set_stage("requirements")
                self.project_memory.save_project(project)
                return PipelineResult(
                    success=False,
                    stage="requirements",
                    message=(
                        "Provider account ownership must be confirmed before "
                        "specialist provider work can proceed. No external "
                        "provider account has been selected or accessed."
                    ),
                    project_id=project.project_id,
                    project_code=project.project_code,
                    data={
                        "classification": classification,
                        "requirements": assessment,
                        "missing_input": "provider_account_owner",
                    },
                )

            # Decompose the user's stated outcome into concrete functions
            # before auditing the registry. This lets unfamiliar platform
            # objectives expose their missing capabilities instead of
            # being treated as generic automation requests.
            objective_analysis = self.objective_capability_analyzer.analyze(
                request.raw_request,
                reasoner=(
                    self.llm_reasoning
                    if classification.categories == ["general_automation"]
                    else None
                ),
            )
            for capability in objective_analysis.required_capabilities:
                if capability not in classification.required_capabilities:
                    classification.required_capabilities.append(capability)

            capability_audit = self.capability_auditor.audit(
                classification.required_capabilities
            )

            tool_selection = self.tool_selector.select(
                classification.required_capabilities
            )

            # A callable simulation is still a production capability gap.
            # Ask the upgrade coordinator to research a real provider adapter
            # instead of treating the reference implementation as sufficient.
            upgrade_candidates = list(capability_audit.missing_capabilities)
            for capability in (
                list(getattr(capability_audit, "simulated_capabilities", []))
                + list(getattr(capability_audit, "local_only_capabilities", []))
            ):
                if capability not in upgrade_candidates:
                    upgrade_candidates.append(capability)

            upgrade_plans = []
            for capability in upgrade_candidates:
                upgrade_plan = self.upgrade_coordinator.plan_upgrade(
                    capability,
                    project_context=request.raw_request,
                )
                upgrade_plans.append(upgrade_plan)

            # -----------------------------------------------------------
            # Upgrade → Re-audit → Re-selection boundary
            #
            # Upgrade registration does not imply executable readiness.
            # The capability auditor and selector both require a callable
            # implementation to be registered before a capability is
            # considered usable.
            # -----------------------------------------------------------
            capability_audit = self.capability_auditor.audit(
                classification.required_capabilities
            )

            tool_selection = self.tool_selector.select(
                classification.required_capabilities
            )

            if not capability_audit.complete:
                missing = ", ".join(
                    capability_audit.missing_capabilities
                )

                project.agent_outputs.update({
                    "request_metadata": project.agent_outputs.get(
                        "request_metadata", {}
                    ),
                    "classification": classification,
                    "objective_analysis": objective_analysis,
                    "capability_audit": capability_audit,
                    "tool_selection": tool_selection,
                    "upgrade_plans": upgrade_plans,
                })
                self.set_stage("capability_upgrade")
                self.project_memory.save_project(project)

                return PipelineResult(
                    success=False,
                    stage="capability_upgrade",
                    message=(
                        "Engineering pipeline is blocked because the "
                        "required capabilities do not yet have executable "
                        f"implementations: {missing}"
                    ),
                    project_id=project.project_id,
                    project_code=project.project_code,
                    data={
                        "request": request,
                        "classification": classification,
                        "objective_analysis": objective_analysis,
                        "capability_audit": capability_audit,
                        "tool_selection": tool_selection,
                        "upgrade_plans": upgrade_plans,
                    },
                )

            if "data_analysis" in classification.categories and request.data is None:
                project.agent_outputs.update({
                    "classification": classification,
                    "capability_audit": capability_audit,
                    "tool_selection": tool_selection,
                    "data_analysis": {
                        "status": "awaiting_input",
                        "required_input": "structured_dataset",
                    },
                })
                self.set_stage("requirements")
                self.project_memory.save_project(project)
                return PipelineResult(
                    success=False,
                    stage="requirements",
                    message=(
                        "Data analysis is available, but this request needs a "
                        "structured dataset before analysis can run. Supply "
                        "records as a list of objects, or connect a supported "
                        "data source through a configured integration."
                    ),
                    project_id=project.project_id,
                    project_code=project.project_code,
                    data={
                        "classification": classification,
                        "capability_audit": capability_audit,
                        "missing_input": "structured_dataset",
                    },
                )

            self.set_stage("architecture")
            architecture = self.architect_agent.design(
                request,
                classification,
                assessment,
            )

            design_specification = None
            design_artifacts = None
            marketing_specification = None
            interior_specification = None
            data_analysis_plan = None
            data_analysis_result = None
            data_analysis_report = None
            analysis_records = None

            if "data_analysis" in classification.categories:
                data_analysis_plan = self.data_analysis_planner.plan(
                    request.raw_request,
                    request.data,
                )
                data_analysis_result = self.data_analysis_executor.execute(
                    data_analysis_plan,
                    request.data,
                )
                project.agent_outputs["data_analysis"] = {
                    "status": "completed" if data_analysis_result.success else "failed",
                    "goal": data_analysis_plan.goal,
                    "operations": [
                        step.operation for step in data_analysis_plan.steps
                    ],
                    "input_row_count": len(request.data),
                    "completed_step_count": len(data_analysis_result.results),
                    "error": data_analysis_result.error,
                }
                if not data_analysis_result.success:
                    self.set_stage("implementation")
                    self.project_memory.save_project(project)
                    return PipelineResult(
                        success=False,
                        stage="implementation",
                        message=(
                            "The data analysis pipeline could not complete: "
                            f"{data_analysis_result.error or 'unknown analysis error'}"
                        ),
                        project_id=project.project_id,
                        project_code=project.project_code,
                        data={
                            "data_analysis_plan": data_analysis_plan,
                            "data_analysis_result": data_analysis_result,
                        },
                    )

                data_analysis_report = build_analysis_report(
                    data_analysis_plan.goal,
                    data_analysis_result,
                    source_row_count=len(request.data),
                )
                project.agent_outputs["data_analysis"]["report"] = data_analysis_report

                # Export a row-level CSV only when the requested plan actually
                # performed a dataset transformation. Summary-only analysis
                # remains aggregate-only and does not expose source rows.
                exportable_transformations = {
                    "clean_duplicates", "fill_missing", "drop_missing", "trim_text"
                }
                for step_result in data_analysis_result.results:
                    if step_result.get("operation") not in exportable_transformations:
                        continue
                    output = step_result.get("result")
                    if isinstance(output, dict):
                        candidate_records = output.get("data")
                        if isinstance(candidate_records, list) and all(
                            isinstance(row, dict) for row in candidate_records
                        ):
                            analysis_records = candidate_records

            if "ui_ux_design" in classification.categories:
                design_specification = (
                    self.design_specification_agent.generate(
                        request=request,
                        classification=classification,
                        assessment=assessment,
                        architecture=architecture,
                    )
                )

                design_artifacts = self.design_artifact_agent.generate(
                    request=request,
                    classification=classification,
                    specification=design_specification,
                )

            if "digital_marketing" in classification.categories:
                marketing_specification = (
                    self.marketing_specification_agent.generate(
                        request=request,
                        classification=classification,
                        assessment=assessment,
                        architecture=architecture,
                    )
                )

            if "interior_design" in classification.categories:
                interior_specification = (
                    self.interior_specification_agent.generate(
                        request=request,
                        classification=classification,
                        assessment=assessment,
                        architecture=architecture,
                    )
                )

            workflow = None
            integration_plan = None
            llm_reasoning = None
            execution_plan = None
            workflow_execution_plan = None
            implementation = None

            if (
                "ui_ux_design" not in classification.categories
                and "digital_marketing" not in classification.categories
                and "interior_design" not in classification.categories
            ):
                self.set_stage("implementation")

                workflow = self.workflow_agent.design(
                    request,
                    architecture,
                )

                integration_plan = self.integration_agent.design(
                    request,
                    architecture,
                )

                llm_reasoning = self.llm_reasoning.analyze(
                    request=request.raw_request,
                    architecture=architecture,
                    workflow=workflow,
                    integration_plan=integration_plan,
                )

                execution_context = {
                    "project_id": project.project_id,
                    "request": request.raw_request,
                    "workflow": workflow,
                    "integration_plan": integration_plan,
                }

                tool_arguments = {
                    "database": {
                        "operation": "prepare",
                        "execution_context": execution_context,
                    },
                    "crm": {
                        "operation": "prepare",
                        "execution_context": execution_context,
                    },
                    "workflow_engine": {
                        "operation": "execute",
                        "workflow": workflow,
                        "approvals": workflow_approvals or {},
                        # Execution remains a dry run unless the caller explicitly
                        # opts in to running the mapped, production-ready actions.
                        "dry_run": not execute_workflows,
                        "execution_context": execution_context,
                    },
                }

                execution_tool_selection = tool_selection
                if "data_analysis" in classification.categories:
                    execution_tool_selection = ToolSelectionResult(
                        required_capabilities=list(tool_selection.required_capabilities),
                        selected_tools=[
                            tool for tool in tool_selection.selected_tools
                            if tool.name != "data_analysis"
                        ],
                        missing_capabilities=list(tool_selection.missing_capabilities),
                        approval_required_tools=[
                            name for name in tool_selection.approval_required_tools
                            if name != "data_analysis"
                        ],
                    )

                execution_plan = self.execution_planner.plan(
                    project=project,
                    tool_selection=execution_tool_selection,
                    tool_arguments=tool_arguments,
                )
                workflow_execution_plan = execution_plan
                workflow = self.workflow_agent.bind_execution_plan(workflow, workflow_execution_plan)
                execution_context["workflow"] = workflow
                tool_arguments["workflow_engine"]["workflow"] = workflow

                workflow_controller = next(
                    (tool for tool in execution_tool_selection.selected_tools if tool.name == "workflow_engine"),
                    None,
                )
                if workflow_controller is not None:
                    execution_tool_selection = ToolSelectionResult(
                        required_capabilities=list(execution_tool_selection.required_capabilities),
                        selected_tools=[workflow_controller],
                        missing_capabilities=list(execution_tool_selection.missing_capabilities),
                        approval_required_tools=[],
                        simulated_tools=list(execution_tool_selection.simulated_tools),
                        production_missing_capabilities=list(execution_tool_selection.production_missing_capabilities),
                    )
                    execution_plan = self.execution_planner.plan(
                        project=project,
                        tool_selection=execution_tool_selection,
                        tool_arguments=tool_arguments,
                    )

                implementation = self.implementation_engine.implement(
                    project=project,
                    tool_selection=execution_tool_selection,
                    execution_plan=execution_plan,
                    tool_arguments=tool_arguments,
                    execution_context=execution_context,
                )

            execution_validation = None
            self.set_stage("qa")

            if "ui_ux_design" in classification.categories:
                qa_plan = self.design_qa_agent.create_qa_plan(
                    request=request,
                    classification=classification,
                    assessment=assessment,
                    specification=design_specification,
                )
            elif "digital_marketing" in classification.categories:
                qa_plan = self.marketing_qa_agent.create_qa_plan(
                    request=request,
                    classification=classification,
                    assessment=assessment,
                    architecture=architecture,
                    specification=marketing_specification,
                )
            elif "interior_design" in classification.categories:
                qa_plan = self.interior_qa_agent.create_qa_plan(
                    request=request,
                    classification=classification,
                    assessment=assessment,
                    specification=interior_specification,
                )
            else:
                qa_plan = self.qa_agent.create_test_plan(
                    request=request,
                    architecture=architecture,
                    workflow=workflow,
                    integration_plan=integration_plan,
                )

            if implementation is not None and any(
                isinstance(item, dict)
                and item.get("tool_name") == "workflow_engine"
                for item in implementation.results
            ):
                execution_validation = self.qa_agent.validate_execution(
                    workflow,
                    implementation,
                )
                validation_project = self.state.get_project()
                if validation_project is not None:
                    validation_project.deployment_readiness[
                        "execution_trace_validation"
                    ] = execution_validation.passed

            self.set_stage("documentation")

            if "ui_ux_design" in classification.categories:
                documentation = (
                    self.design_documentation_agent.generate(
                        request=request,
                        classification=classification,
                        specification=design_specification,
                        qa_plan=qa_plan,
                    )
                )
            elif "digital_marketing" in classification.categories:
                documentation = self.marketing_documentation_agent.generate(
                    request=request,
                    classification=classification,
                    assessment=assessment,
                    architecture=architecture,
                    specification=marketing_specification,
                    qa_plan=qa_plan,
                )
            elif "interior_design" in classification.categories:
                documentation = self.interior_documentation_agent.generate(
                    request=request,
                    classification=classification,
                    specification=interior_specification,
                    qa_plan=qa_plan,
                )
            else:
                documentation = self.documentation_agent.generate(
                    request=request,
                    architecture=architecture,
                    workflow=workflow,
                    integration_plan=integration_plan,
                    qa_plan=qa_plan,
                )

            self.set_stage("client_update")

            project = self.state.get_project()

            if project is None:
                raise RuntimeError(
                    "Active project disappeared before Client Copilot stage."
                )

            copilot_report = self.client_copilot.generate_report(project)

            self.set_stage("delivery")

            if "ui_ux_design" in classification.categories:
                delivery_package = (
                    self.design_delivery_agent.prepare(
                        request=request,
                        project_id=project_id,
                        classification=classification,
                        specification=design_specification,
                        qa_plan=qa_plan,
                        documentation=documentation,
                    )
                )
            elif "digital_marketing" in classification.categories:
                delivery_package = self.marketing_delivery_agent.prepare(
                    request=request,
                    classification=classification,
                    assessment=assessment,
                    architecture=architecture,
                    specification=marketing_specification,
                    documentation=documentation,
                    qa_plan=qa_plan,
                )
            elif "interior_design" in classification.categories:
                delivery_package = self.interior_delivery_agent.prepare(
                    request=request,
                    project_id=project_id,
                    classification=classification,
                    specification=interior_specification,
                    qa_plan=qa_plan,
                    documentation=documentation,
                )
            else:
                delivery_package = self.delivery_agent.prepare(
                    request=request,
                    project_id=project_id,
                    artifact_evidence={
                        "request": request,
                        "requirements": assessment,
                        "classification": classification,
                        "architecture": architecture,
                        "workflow": workflow,
                        "integration_plan": integration_plan,
                        "implementation": implementation,
                        "execution_validation": execution_validation,
                        "data_analysis_report": data_analysis_report,
                        "analysis_records": analysis_records,
                        "design_artifacts": design_artifacts,
                        "qa_plan": qa_plan,
                        "documentation": documentation,
                    },
                )

            project = self.state.get_project()

            if project is None:
                raise RuntimeError(
                    "Active project disappeared before lifecycle update."
                )

            production_readiness = None
            deployment_authorization = None
            deployment_result = None
            deployment_audit = None

            service_execution_pending = False
            if "ui_ux_design" in classification.categories:
                self.lifecycle.mark_ready_for_final_review(project)
                self.lifecycle.mark_awaiting_service_execution(project)
                service_execution_pending = True
            elif "digital_marketing" in classification.categories:
                self.lifecycle.mark_ready_for_final_review(project)
                self.lifecycle.mark_awaiting_service_execution(project)
                service_execution_pending = True
            elif "interior_design" in classification.categories:
                self.lifecycle.mark_ready_for_final_review(project)
                self.lifecycle.mark_awaiting_service_execution(project)
                service_execution_pending = True
            else:
                self.lifecycle.mark_ready_for_final_review(project)

                production_readiness = self.production_gate.evaluate(
                    delivery_package,
                    capability_audit=capability_audit,
                )

                project = self.state.get_project()

                if project is None:
                    raise RuntimeError(
                        "Active project disappeared after production readiness evaluation."
                    )

                if not production_readiness.ready:
                    self.lifecycle.mark_blocked_for_deployment(project)

                if project is None:
                    raise RuntimeError(
                        "Active project disappeared before deployment authorization."
                    )

                deployment_authorization = (
                    self.deployment_authorization_gate.evaluate(
                        project=project,
                        production_readiness=production_readiness,
                    )
                )

                if deployment_authorization.authorized:
                    self.lifecycle.mark_authorized_for_deployment(project)

                deployment_result = self.deployment_executor.execute(
                    project=project,
                    authorization=deployment_authorization,
                    target=deployment_target,
                    execution_approval=deployment_execution_approval,
                )
                deployment_result = self.deployment_executor.verify_deployment(
                    deployment_result
                )

                if (
                    deployment_result.success
                    and deployment_result.mode == "dry_run"
                    and deployment_result.status == "SIMULATED_SUCCESS"
                ):
                    self.lifecycle.mark_deployment_simulated(project)

                deployment_audit = self.deployment_audit.record(
                    project=project,
                    authorization=deployment_authorization,
                    deployment_result=deployment_result,
                )

            if project is not None:
                # A newly engineered workflow invalidates any prior client
                # approval and compiled contract. Approval must be renewed.
                project.agent_outputs.pop("client_workflow_approval", None)
                project.agent_outputs.pop("client_task_contract", None)
                project.agent_outputs.pop("client_runtime_package", None)
                project.agent_outputs.pop("client_runtime_package_export", None)
                project.agent_outputs.pop("client_runtime_package_status", None)
                project.requirements = assessment.known_requirements
                project.architecture = architecture
                project.workflow = workflow
                project.integrations = (
                    list(integration_plan.integrations)
                    if integration_plan is not None
                    else []
                )
                client_runtime_manifest = build_client_runtime_manifest(
                    project_id=project.project_id,
                    project_code=project.project_code,
                    client_name=project.client_name,
                    required_capabilities=classification.required_capabilities,
                    integrations=project.integrations,
                    workflow_trigger=getattr(workflow, "trigger", ""),
                )
                client_runtime_package = build_client_runtime_package(client_runtime_manifest)

                # Export only real specialist outputs. The runtime package above
                # remains a scaffold and is deliberately not counted as a deliverable.
                artifact_package = build_client_artifact_package(
                    project_id=project.project_id,
                    project_code=project.project_code,
                    client_name=project.client_name,
                    outputs={
                        "requirements": assessment,
                        "classification": classification,
                        "architecture": architecture,
                        "workflow": workflow,
                        "integration_plan": integration_plan,
                        "implementation": implementation,
                        "execution_validation": execution_validation,
                        "data_analysis_report": data_analysis_report,
                        "analysis_records": analysis_records,
                        "design_specification": design_specification,
                        "design_artifacts": design_artifacts,
                        "marketing_specification": marketing_specification,
                        "interior_specification": interior_specification,
                        "qa_plan": qa_plan,
                        "documentation": documentation,
                    },
                )
                artifact_root = Path(
                    os.environ.get(
                        "AUTO_ENGINE_ARTIFACT_ROOT",
                        "artifacts/client-deliverables",
                    )
                )
                delivery_version = datetime.now(timezone.utc).strftime(
                    "%Y%m%dT%H%M%S%fZ"
                )
                client_artifact_export = write_client_artifact_package(
                    artifact_package,
                    artifact_root
                    / artifact_package["project_directory"]
                    / f"delivery-{delivery_version}",
                    write_coordinator=self.project_memory.write_coordinator,
                )
                if hasattr(delivery_package, "exported_files"):
                    delivery_package.exported_files = [
                        item["filename"]
                        for item in client_artifact_export["files"]
                    ]
                    delivery_package.export_manifest = client_artifact_export["manifest"]
                if hasattr(delivery_package, "outstanding_items"):
                    delivery_package.outstanding_items = [
                        item for item in delivery_package.outstanding_items
                        if "Export the actual client deliverables" not in item
                    ]

                if service_execution_pending:
                    project.agent_outputs["service_execution"] = {
                        "status": "awaiting_external_execution",
                        "route": "external_platform",
                        "required_evidence": [
                            "authorised platform/workspace reference",
                            "client pre-execution approval reference",
                            "actual execution reference",
                            "verification reference",
                            "client acceptance reference",
                        ],
                        "note": (
                            "Specifications and handoff preparation are not proof "
                            "that work was executed in the external platform."
                        ),
                    }

                project.agent_outputs.update({
                    "classification": classification,
                    "capability_audit": capability_audit,
                    "tool_selection": tool_selection,
                    "execution_plan": execution_plan,
                    "workflow_execution_plan": workflow_execution_plan,
                    "implementation": implementation,
                    "llm_reasoning": llm_reasoning,
                    "upgrade_plans": upgrade_plans,
                    "qa_plan": qa_plan,
                    "execution_validation": execution_validation,
                    "documentation": documentation,
                    "client_copilot": copilot_report,
                    "delivery": delivery_package,
                    "service_execution": project.agent_outputs.get("service_execution"),
                    "client_runtime_manifest": client_runtime_manifest,
                    "client_runtime_package": client_runtime_package,
                    "client_artifact_export": client_artifact_export,
                    "production_readiness": production_readiness,
                    "production_execution_ready": (
                        production_readiness.ready
                        if production_readiness is not None
                        else None
                    ),
                    "production_missing_capabilities": list(
                        getattr(
                            capability_audit,
                            "production_missing_capabilities",
                            [],
                        )
                    ),
                    "deployment_authorization": deployment_authorization,
                    "deployment_result": deployment_result,
                })

                project.current_stage = "delivery"
                # Refresh the Custodian report after delivery artifacts exist so
                # the final milestone reflects the actual package and readiness evidence.
                copilot_report = self.client_copilot.record_stage_update(project)

                self.project_memory.save_project(project)

            self.state.set_action("engineering_pipeline_completed")

            execution_completed = (
                bool(implementation.success)
                if implementation is not None
                else (
                    bool(data_analysis_result.success)
                    if data_analysis_result is not None
                    else True
                )
            )
            if implementation is not None and any(
                isinstance(item, dict)
                and item.get("tool_name") == "workflow_engine"
                for item in implementation.results
            ):
                execution_completed = bool(
                    execution_completed
                    and execution_validation is not None
                    and execution_validation.passed
                )

            if service_execution_pending:
                execution_completed = False

            return PipelineResult(
                success=execution_completed,
                stage="delivery",
                message=(
                    "Specialist planning and QA preparation are complete, but actual external-platform execution and verification are still pending."
                    if service_execution_pending
                    else (
                    "Engineering preparation reached delivery, but workflow "
                    "execution remains pending or failed; production deployment "
                    "must remain blocked."
                    if not execution_completed
                    else (
                        "Engineering preparation completed, but production "
                        "deployment is blocked by readiness checks."
                        if production_readiness is not None
                        and not production_readiness.ready
                        else "Engineering pipeline completed successfully."
                    ))
                ),
                project_id=project_id,
                data={
                    "request": request,
                    "requirements": assessment,
                    "classification": classification,
                    "capability_audit": capability_audit,
                    "tool_selection": tool_selection,
                    "execution_plan": execution_plan,
                    "implementation": implementation,
                    "llm_reasoning": llm_reasoning,
                    "upgrade_plans": upgrade_plans,
                    "architecture": architecture,
                    "design_specification": design_specification,
                    "design_artifacts": design_artifacts,
                    "marketing_specification": marketing_specification,
                    "interior_specification": interior_specification,
                    "data_analysis_plan": data_analysis_plan,
                    "data_analysis_result": data_analysis_result,
                    "data_analysis_report": data_analysis_report,
                    "data_analysis_report_json": (
                        export_analysis_report(data_analysis_report)
                        if data_analysis_report is not None
                        else None
                    ),
                    "workflow": workflow,
                    "integration_plan": integration_plan,
                    "llm_reasoning": llm_reasoning,
                    "qa_plan": qa_plan,
                    "execution_validation": execution_validation,
                    "documentation": documentation,
                    "client_copilot": copilot_report,
                    "delivery": delivery_package,
                    "client_artifact_export": project.agent_outputs.get("client_artifact_export"),
                    "service_execution": project.agent_outputs.get("service_execution"),
                    "production_readiness": production_readiness,
                    "deployment_authorization": deployment_authorization,
                    "deployment_result": deployment_result,
                    "execution_completed": execution_completed,
                },
            )

        except Exception as exc:
            self.state.set_error(str(exc))

            project = self.state.get_project()

            return PipelineResult(
                success=False,
                stage=project.current_stage if project else "unknown",
                message=f"Engineering pipeline failed: {exc}",
                project_id=project.project_id if project else None,
            )

    def register_provider_adapter(
        self,
        adapter: ProviderAdapterProfile,
        *,
        executor=None,
    ) -> None:
        """Register an adapter profile and its callable implementation."""
        self.provider_connection_registry.register_adapter(adapter, executor=executor)

    def register_provider_connection(self, connection: ProviderConnection) -> None:
        """Register non-secret account metadata for an owner- or client-controlled provider."""
        self.provider_connection_registry.register_connection(connection)

    def resolve_project_provider_execution(
        self,
        project_id: str,
        *,
        provider: str,
        capability: str,
        operation: str,
        account_owner: Optional[str] = None,
        purpose: str,
        requested_by: str = "engine_owner",
    ) -> ProviderExecutionResolution:
        """Resolve a project's provider/account before specialist execution.

        The account owner must be explicitly selected in this call or in the
        original project request. No owner/client account fallback is permitted.
        Only resolution and authorization metadata are persisted; credentials
        remain outside project state in the configured secret store.
        """
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")

        if account_owner is None:
            account_owner = project.agent_outputs.get("request_metadata", {}).get(
                "provider_account_owner"
            )
        if account_owner not in {"engine_owner", "client"}:
            raise ValueError(
                "Provider account ownership must be explicitly selected as "
                "engine_owner or client before provider resolution."
            )

        resolution = self.provider_connection_registry.resolve(
            provider=provider,
            capability=capability,
            operation=operation,
            account_owner=account_owner,
            purpose=purpose,
            requested_by=requested_by,
        )
        record = resolution.to_record()
        project.agent_outputs.setdefault(
            "provider_execution_resolutions", []
        ).append(record)

        if resolution.authorization_request is not None:
            project.agent_outputs.setdefault(
                "provider_authorization_requests", []
            ).append({
                "provider": resolution.authorization_request.provider,
                "requested_by": resolution.authorization_request.requested_by,
                "account_owner": resolution.authorization_request.account_owner,
                "purpose": resolution.authorization_request.purpose,
                "required_scopes": list(
                    resolution.authorization_request.required_scopes
                ),
                "missing_scopes": list(
                    resolution.authorization_request.missing_scopes
                ),
                "connection_id": resolution.authorization_request.connection_id,
            })

        self.project_memory.record_event(
            project.project_id,
            event_type="provider_execution_resolved",
            details={
                "provider": resolution.provider,
                "capability": resolution.capability,
                "operation": resolution.operation,
                "account_owner": resolution.account_owner,
                "status": resolution.status,
                "adapter_id": resolution.adapter_id,
                "connection_id": resolution.connection_id,
            },
        )
        self.project_memory.save_project(project)
        return resolution

    def execute_project_provider_operation(
        self,
        project_id: str,
        *,
        provider: str,
        capability: str,
        operation: str,
        purpose: str,
        arguments: Optional[Dict[str, Any]] = None,
        account_owner: Optional[str] = None,
        requested_by: str = "engine_owner",
    ) -> Dict[str, Any]:
        """Resolve and invoke one registered provider operation for a project.

        Operation arguments are transient. Only the minimal execution reference
        and resolved account metadata are persisted; adapter credentials and
        provider response payloads are never copied into project state.
        """
        resolution = self.resolve_project_provider_execution(
            project_id,
            provider=provider,
            capability=capability,
            operation=operation,
            account_owner=account_owner,
            purpose=purpose,
            requested_by=requested_by,
        )
        if resolution.status != "ready":
            return {
                "status": resolution.status,
                "provider": resolution.provider,
                "operation": resolution.operation,
                "account_owner": resolution.account_owner,
                "reason": resolution.reason,
            }

        execution = self.provider_connection_registry.execute(
            resolution,
            arguments=arguments,
        )
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found after provider execution: {project_id}")
        project.agent_outputs.setdefault("provider_execution_results", []).append(execution)
        self.project_memory.record_event(
            project.project_id,
            event_type="provider_operation_executed",
            details={
                "provider": execution["provider"],
                "operation": execution["operation"],
                "account_owner": execution["account_owner"],
                "connection_id": execution["connection_id"],
                "execution_reference": execution["execution_reference"],
            },
        )
        self.project_memory.save_project(project)
        return execution

    def configure_backup_automation(
        self,
        *,
        pause_writers=None,
        resume_writers=None,
        config=None,
    ):
        """Configure scheduled backups with the host runtime's writer controls.

        The application lifecycle must supply callbacks that pause every
        project/archive and client-deliverables writers and wait for all in-flight writes to finish. No scheduler
        is started during import or Orchestrator construction.
        """
        from app.core.archive_automation import (
            BackupAutomationConfig,
            BackupAutomationService,
            backup_automation_from_environment,
        )

        # ProjectMemory and client artifact export share this process-safe
        # coordinator. Its exclusive pause waits for all cooperating workers.
        coordinator = self.project_memory.write_coordinator
        pause_writers = pause_writers or coordinator.pause_writers
        resume_writers = resume_writers or coordinator.resume_writers

        if config is None:
            self.backup_automation = backup_automation_from_environment(
                projects_dir=self.project_memory.base_dir,
                pause_writers=pause_writers,
                resume_writers=resume_writers,
            )
        else:
            if not isinstance(config, BackupAutomationConfig):
                raise TypeError("config must be a BackupAutomationConfig instance.")
            self.backup_automation = BackupAutomationService(
                config,
                pause_writers=pause_writers,
                resume_writers=resume_writers,
            )
        return self.backup_automation.status()

    def start_backup_automation(self, *, run_immediately: bool = True):
        """Start configured scheduled backups from the application lifecycle."""
        if self.backup_automation is None:
            raise RuntimeError(
                "Backup automation is not configured with runtime writer controls."
            )
        self.backup_automation.start(run_immediately=run_immediately)
        return self.backup_automation.status()

    def stop_backup_automation(self, timeout: float = 30.0):
        """Gracefully stop the backup scheduler during application shutdown."""
        if self.backup_automation is None:
            return {"state": "NOT_CONFIGURED", "stopped": True}
        stopped = self.backup_automation.stop(timeout=timeout)
        return {"state": self.backup_automation.status()["state"], "stopped": stopped}

    def get_backup_automation_status(self):
        """Return the last backup, recovery drill, and scheduler error status."""
        if self.backup_automation is None:
            return {"state": "NOT_CONFIGURED"}
        return self.backup_automation.status()

    def create_project_archive_backup(
        self,
        backup_root,
        *,
        quiescence_confirmed: bool = False,
        additional_sources=None,
    ):
        """Create a verified backup of project records and selected deliverables."""
        return self.project_memory.create_project_archive_backup(
            backup_root,
            quiescence_confirmed=quiescence_confirmed,
            additional_sources=additional_sources,
        )

    def verify_project_archive_backup(self, backup_path):
        """Verify a project archive backup before any recovery attempt."""
        return self.project_memory.verify_project_archive_backup(backup_path)

    def restore_project_archive_backup(self, backup_path, destination):
        """Restore an archive into a separate directory without replacing live data."""
        return self.project_memory.restore_project_archive_backup(
            backup_path,
            destination,
        )

    def preview_project_version_restore(
        self,
        project_reference: str,
        version_number: int,
    ):
        """Show the impact of recovering an archived engineering record."""
        return self.project_memory.preview_project_version_restore(
            project_reference,
            version_number,
        )

    def restore_project_version(
        self,
        project_reference: str,
        version_number: int,
        *,
        confirmed_project_code: str,
        approved_by: str,
        approval_reference: str,
    ):
        """Restore a project record only after explicit Custodian approval."""
        return self.project_memory.restore_project_version(
            project_reference,
            version_number,
            confirmed_project_code=confirmed_project_code,
            approved_by=approved_by,
            approval_reference=approval_reference,
        )

    def hand_over_client_project(
        self,
        project_id: str,
        evidence: ClientHandoverEvidence,
    ):
        """Record client handover only after its evidence gates pass."""
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        return self.client_handover_manager.hand_over(project, evidence)

    def set_client_delivery_preferences(
        self,
        project_id: str,
        preferences: ClientDeliveryPreferences,
    ) -> Dict[str, Any]:
        """Persist the client's selected delivery destinations for this project."""
        if not isinstance(preferences, ClientDeliveryPreferences):
            raise TypeError("preferences must be ClientDeliveryPreferences.")
        record = preferences.to_record()
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        project.agent_outputs["client_delivery_preferences"] = record
        self.project_memory.record_event(
            project.project_id,
            event_type="client_delivery_preferences_recorded",
            details={
                "channels": [
                    {
                        "channel": item["channel"],
                        "platform": item.get("platform", ""),
                    }
                    for item in record["channels"]
                ]
            },
        )
        self.project_memory.save_project(project)
        return record

    def record_service_execution(
        self,
        project_id: str,
        evidence: ServiceExecutionEvidence,
        *,
        evidence_verifier,
    ) -> Dict[str, Any]:
        """Record service execution only after an independent evidence verifier accepts it."""
        if not isinstance(evidence, ServiceExecutionEvidence):
            raise TypeError("evidence must be ServiceExecutionEvidence.")
        record = evidence.to_record()
        if not callable(evidence_verifier):
            raise TypeError("An independent evidence_verifier callback is required.")
        if evidence_verifier(evidence) is not True:
            raise PermissionError("External service execution evidence was not verified.")
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")

        classification = project.agent_outputs.get("classification")
        categories = (
            classification.get("categories", [])
            if isinstance(classification, dict)
            else getattr(classification, "categories", [])
        )

        if not project.agent_outputs.get("client_delivery_preferences"):
            raise RuntimeError(
                "Record the client's delivery preferences before completing service work."
            )
        if evidence.route == "external_platform":
            provider_records = project.agent_outputs.get(
                "provider_execution_results", []
            )
            matching_provider_execution = any(
                isinstance(item, dict)
                and item.get("status") == "executed"
                and str(item.get("provider", "")).casefold()
                    == evidence.provider.casefold()
                and item.get("operation") == evidence.provider_operation
                and item.get("capability") == evidence.provider_capability
                and item.get("account_owner") == evidence.provider_account_owner
                and item.get("connection_id") == evidence.provider_connection_id
                and item.get("adapter_id") == evidence.provider_adapter_id
                and item.get("execution_reference") == evidence.execution_reference
                for item in provider_records
            )
            if not matching_provider_execution:
                raise PermissionError(
                    "External service completion requires a matching successful "
                    "provider execution record for provider, operation, capability, "
                    "account owner, connection, adapter, and execution reference."
                )
        if project.status not in {
            ProjectLifecycle.AWAITING_SERVICE_EXECUTION,
            ProjectLifecycle.READY_FOR_FINAL_REVIEW,
        }:
            raise RuntimeError(
                "Service execution can only be recorded for a project awaiting execution or final review."
            )

        if evidence.route == "external_platform":
            if project.status != ProjectLifecycle.AWAITING_SERVICE_EXECUTION:
                raise RuntimeError(
                    "External-platform specialist work must be awaiting service execution."
                )
            completion_by_category = {
                "ui_ux_design": self.lifecycle.mark_design_handoff_completed,
                "digital_marketing": self.lifecycle.mark_marketing_handoff_completed,
                "interior_design": self.lifecycle.mark_interior_handoff_completed,
            }
            completion = next(
                (completion_by_category[item] for item in categories
                 if item in completion_by_category),
                None,
            )
            if completion is None:
                raise RuntimeError(
                    "This project is not classified for an external-platform specialist service."
                )
            completion(project)
        else:
            self.lifecycle.mark_service_completed(project)

        record["status"] = "verified_execution_recorded"

        project.agent_outputs["service_execution"] = record
        project.agent_outputs["service_execution_recorded_at"] = datetime.now(
            timezone.utc
        ).isoformat()
        self.project_memory.record_event(
            project.project_id,
            event_type="service_execution_evidence_recorded",
            details={
                "route": evidence.route,
                "provider": evidence.provider,
                "execution_reference": evidence.execution_reference,
                "verification_reference": evidence.verification_reference,
            },
        )
        self.project_memory.save_project(project)
        return record

    def verify_client_independence(
        self,
        project_id: str,
        report: Optional[Dict[str, Any]] = None,
        signature_verifier: Optional[Any] = None,
    ):
        """Import independently signed evidence generated while Auto Engine was stopped.

        This method deliberately does not run the product probes itself:
        doing so from inside Auto Engine could never prove that Auto Engine
        was stopped during those probes.
        """
        if report is None or signature_verifier is None:
            raise RuntimeError(
                "Independence must be tested by an external verifier while Auto Engine is stopped; "
                "submit its signed report after Auto Engine restarts."
            )
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        return self.external_independence_report_importer.import_report(
            project,
            report,
            signature_verifier,
        )

    def open_client_maintenance_engagement(
        self,
        project_id: str,
        authorization: MaintenanceAuthorization,
    ):
        """Open a new engagement only after fresh client authorization."""
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        return self.client_maintenance_manager.open_engagement(project, authorization)

    def record_client_maintenance_change(
        self,
        project_id: str,
        engagement_id: str,
        evidence: MaintenanceChangeEvidence,
    ):
        """Record a scoped maintenance change and its test/rollback evidence."""
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        return self.client_maintenance_manager.record_change(
            project, engagement_id, evidence
        )

    def close_client_maintenance_engagement(
        self,
        project_id: str,
        engagement_id: str,
        evidence: MaintenanceClosureEvidence,
    ):
        """Close maintenance after client return and access revocation are evidenced."""
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        return self.client_maintenance_manager.close_engagement(
            project, engagement_id, evidence
        )

    def revoke_client_maintenance_engagement(
        self,
        project_id: str,
        engagement_id: str,
        *,
        revoked_by: str,
        revocation_reference: str,
    ):
        """Record externally completed access revocation for a maintenance engagement."""
        project = self.recover_project(project_id)
        if project is None:
            raise ValueError(f"Project not found: {project_id}")
        return self.client_maintenance_manager.revoke_engagement(
            project,
            engagement_id,
            revoked_by=revoked_by,
            revocation_reference=revocation_reference,
        )

    def get_status(self) -> Dict[str, Any]:
        """Return the current engine state."""

        return self.state.snapshot()


orchestrator = Orchestrator()
