"""Controlled capability upgrade coordinator for Auto Engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from app.upgrade.artifact_store import (
    ArtifactSnapshot,
    ArtifactStore,
    artifact_store as default_artifact_store,
)
from app.upgrade.approval_manager import (
    ApprovalManager,
    ApprovalRequest,
    approval_manager as default_approval_manager,
)

from app.tools.registry import ToolDefinition, ToolRegistry, tool_registry
from app.tools.executor import (
    ImplementationApproval,
    ToolExecutor,
    tool_executor,
)
from app.upgrade.sandboxed_implementation import SandboxedArtifactImplementation
from app.upgrade.capability_audit import (
    CapabilityAuditResult,
    CapabilityAuditor,
)
from app.upgrade.researcher import (
    CapabilityResearchRequest,
    CapabilityResearchResult,
    CapabilityResearcher,
    CapabilityDiscovery,
    capability_researcher,
)
from app.upgrade.upgrade_lab import (
    UpgradeEvaluation,
    UpgradeLab,
    upgrade_lab,
)
from app.upgrade.security_gate import (
    SecurityGateResult,
    AutomatedUpgradeGate,
    automated_upgrade_gate,
)
from app.upgrade.sandbox_validator import (
    SandboxValidationResult,
    SandboxValidator,
    sandbox_validator,
)
from app.upgrade.isolated_sandbox import (
    IsolatedSandboxResult,
    IsolatedSandboxRunner,
    isolated_sandbox_runner,
)
from app.upgrade.version_manager import (
    CapabilityVersion,
    VersionManager,
    version_manager,
)
from app.upgrade.capability_activator import (
    CapabilityActivator,
    capability_activator,
)
from app.upgrade.evidence_verifier import (
    CapabilityVerificationEvidence,
    CapabilityEvidenceVerifier,
    capability_evidence_verifier,
)
from app.upgrade.capability_specification import (
    CapabilityDesign,
    CapabilitySpecification,
    CapabilitySpecificationBuilder,
    capability_specification_builder,
)
from app.upgrade.code_generator import (
    CapabilityCodeGenerator,
    CapabilityGenerationResult,
)


@dataclass
class UpgradeCandidate:
    """One evaluated solution for a missing capability."""

    capability: str
    solution_name: str
    evaluation: UpgradeEvaluation


@dataclass
class UpgradePlan:
    """Complete controlled upgrade plan."""

    capability: str
    audit: CapabilityAuditResult
    research: Optional[CapabilityResearchResult] = None
    specifications: List[CapabilitySpecification] = field(default_factory=list)
    candidates: List[UpgradeCandidate] = field(default_factory=list)
    selected_solution: Optional[str] = None
    version: Optional[CapabilityVersion] = None

    # Automated security pipeline results.
    security_gate: Optional[SecurityGateResult] = None
    sandbox_validation: Optional[SandboxValidationResult] = None
    isolated_validation: Optional[IsolatedSandboxResult] = None
    generation_result: Optional[CapabilityGenerationResult] = None
    artifact_snapshot: Optional[ArtifactSnapshot] = None
    approval_request: Optional[ApprovalRequest] = None
    automated_tests_passed: bool = False

    # Final automated decision state.
    decision: str = "not_started"
    status: str = "proposed"
    quarantined: bool = False
    ready_for_activation: bool = False
    activation_result: Optional[str] = None
    reasons: List[str] = field(default_factory=list)

    # Legacy compatibility field. It is no longer used as a human gate.
    ready_for_approval: bool = False

    message: str = ""


class UpgradeCoordinator:
    """Coordinate automated capability discovery and security validation."""

    name = "upgrade_coordinator"

    def __init__(
        self,
        registry: Optional[ToolRegistry] = None,
        auditor: Optional[CapabilityAuditor] = None,
        researcher: Optional[CapabilityResearcher] = None,
        lab: Optional[UpgradeLab] = None,
        versions: Optional[VersionManager] = None,
        security_gate: Optional[AutomatedUpgradeGate] = None,
        sandbox: Optional[SandboxValidator] = None,
        isolated_sandbox: Optional[IsolatedSandboxRunner] = None,
        activator: Optional[CapabilityActivator] = None,
        evidence_verifier: Optional[CapabilityEvidenceVerifier] = None,
        artifact_store: Optional[ArtifactStore] = None,
        approvals: Optional[ApprovalManager] = None,
        specification_builder: Optional[CapabilitySpecificationBuilder] = None,
        code_generator: Optional[CapabilityCodeGenerator] = None,
        executor: Optional[ToolExecutor] = None,
        reasoner: Optional[object] = None,
    ) -> None:
        self.registry = registry or tool_registry
        self.auditor = auditor or CapabilityAuditor(self.registry)
        self.researcher = researcher or capability_researcher
        self.lab = lab or upgrade_lab
        self.versions = versions or version_manager
        self.security_gate = security_gate or automated_upgrade_gate
        self.sandbox = sandbox or sandbox_validator
        self.isolated_sandbox = isolated_sandbox or isolated_sandbox_runner
        self.activator = activator or CapabilityActivator(self.registry)
        self.evidence_verifier = (
            evidence_verifier or capability_evidence_verifier
        )
        self.artifact_store = artifact_store or default_artifact_store
        self.approvals = approvals or default_approval_manager
        self.specification_builder = (
            specification_builder or capability_specification_builder
        )
        self.code_generator = code_generator
        self.executor = executor or (
            tool_executor
            if registry is None and approvals is None
            else ToolExecutor(
                registry=self.registry,
                approval_manager=self.approvals,
            )
        )
        self.reasoner = reasoner

    def plan_upgrade(
        self,
        capability: str,
        *,
        project_context: str = "",
        required_functions: Optional[List[str]] = None,
        constraints: Optional[List[str]] = None,
        proposed_version: str = "0.1.0",
        artifact_dir: Optional[str] = None,
        sandbox_image: Optional[str] = None,
        verification_evidence: Optional[
            CapabilityVerificationEvidence
        ] = None,
        capability_design: Optional[CapabilityDesign] = None,
        generate_implementation: bool = False,
        generated_artifact_dir: Optional[str] = None,
    ) -> UpgradePlan:
        """Run the automated capability upgrade security pipeline.

        Automated checks do not constitute human approval.

        The coordinator does not install packages, execute downloaded code,
        or activate an unregistered implementation. Capability proposals remain
        disabled until a human approves them and an executable implementation
        is separately registered and tested. Failed security checks are quarantined.
        """

        capability = capability.strip().lower()

        if not capability:
            raise ValueError("Capability cannot be empty.")
        if generate_implementation and artifact_dir:
            raise ValueError(
                "Supply either an existing artifact_dir or request generation, not both."
            )
        if generate_implementation and not generated_artifact_dir:
            raise ValueError(
                "A fresh generated_artifact_dir is required when generation is requested."
            )
        if not generate_implementation and generated_artifact_dir:
            raise ValueError(
                "generated_artifact_dir requires generate_implementation=True."
            )

        # ---------------------------------------------------------------
        # 1. Capability Audit
        # ---------------------------------------------------------------
        audit = self.auditor.audit([capability])

        plan = UpgradePlan(
            capability=capability,
            audit=audit,
        )

        if audit.production_complete:
            plan.decision = "already_available"
            plan.status = "active"
            plan.message = (
                f"Capability '{capability}' is verified production-ready."
            )
            return plan

        # ---------------------------------------------------------------
        # 2. Capability Research
        # ---------------------------------------------------------------
        research_request = CapabilityResearchRequest(
            capability=capability,
            project_context=project_context,
            required_functions=list(required_functions or []),
            constraints=list(constraints or []),
        )

        research = self.researcher.research(research_request)
        plan.research = research

        # ---------------------------------------------------------------
        # 3. Independent Verification
        # ---------------------------------------------------------------
        # Research output is untrusted proposal data. Bind only explicitly
        # supplied independent evidence to each discovered solution.
        verification_results = {}
        for discovery in research.discoveries:
            verification = self.evidence_verifier.verify(
                discovery,
                capability=capability,
                evidence=verification_evidence,
            )
            verification_results[discovery.name] = verification

            discovery.provenance_verified = verification.provenance_verified
            discovery.security_metadata_verified = (
                verification.security_metadata_verified
            )
            discovery.integration_method_verified = (
                verification.integration_method_verified
            )
            discovery.provider_identity_verified = (
                verification.provider_identity_verified
            )
            discovery.verification_notes = list(verification.notes)

        # Convert each discovery into an explicit implementation contract.
        # A source URL alone is not proof: the independent verifier must
        # confirm the exact solution and capability before generation.
        for discovery in research.discoveries:
            verification = verification_results[discovery.name]
            design = capability_design
            if design is None and self.reasoner is not None and verification.verified:
                design_method = getattr(self.reasoner, "design_capability", None)
                if callable(design_method):
                    design = design_method(
                        research_request,
                        discovery,
                        verification,
                    )
            plan.specifications.append(
                self.specification_builder.build(
                    research_request,
                    discovery,
                    design,
                    verification=verification,
                )
            )

        # ---------------------------------------------------------------
        # 4. Upgrade Lab
        # ---------------------------------------------------------------
        for discovery in research.discoveries:
            evaluation = self.lab.evaluate(discovery)

            plan.candidates.append(
                UpgradeCandidate(
                    capability=capability,
                    solution_name=discovery.name,
                    evaluation=evaluation,
                )
            )

        # Only candidates that are compatible, security-acceptable, and
        # testable may proceed to the deterministic security gate.
        viable_candidates = [
            candidate
            for candidate in plan.candidates
            if (
                candidate.evaluation.compatible
                and candidate.evaluation.security_acceptable
                and candidate.evaluation.testable
            )
        ]

        # Prefer specific official/external platform integrations over
        # generic API providers and internal implementations.
        # This changes candidate ordering only; all existing security
        # and sandbox checks remain unchanged.
        solution_priority = {
            "external_platform": 0,
            "external_api": 1,
            "internal": 2,
        }

        viable_candidates.sort(
            key=lambda candidate: solution_priority.get(
                self._find_discovery(
                    research.discoveries,
                    candidate.solution_name,
                ).solution_type
                if self._find_discovery(
                    research.discoveries,
                    candidate.solution_name,
                )
                else "",
                99,
            )
        )

        if not viable_candidates:
            plan.decision = "quarantine"
            plan.status = "quarantined"
            plan.quarantined = True

            for discovery in research.discoveries:
                if discovery.verification_notes:
                    plan.reasons.extend(
                        f"{discovery.name}: {note}"
                        for note in discovery.verification_notes
                    )

            plan.reasons.append(
                "No compatible, secure, and independently verified upgrade "
                "candidate was found."
            )
            plan.message = (
                f"No viable upgrade candidate was found for "
                f"capability '{capability}'. Independent verification "
                "evidence is required before automatic approval."
            )
            return plan

        # ---------------------------------------------------------------
        # 4. Automated Security Gate
        # 5. Sandbox Validation
        # 6. Automated Pre-Activation Validation
        # ---------------------------------------------------------------
        for candidate in viable_candidates:
            discovery = self._find_discovery(
                research.discoveries,
                candidate.solution_name,
            )

            if discovery is None:
                continue

            security_result = self.security_gate.evaluate(
                discovery,
                candidate.evaluation,
            )

            plan.security_gate = security_result

            if not security_result.approved:
                plan.reasons.extend(security_result.reasons)

                # A prohibited/dangerous capability is a rejection.
                if (
                    security_result.decision == "quarantine"
                    and any(
                        not check.passed
                        and check.name == "capability_policy"
                        for check in security_result.checks
                    )
                ):
                    plan.decision = "reject"
                    plan.status = "rejected"
                    plan.quarantined = False
                    plan.reasons.append(
                        "Capability is prohibited from automatic activation."
                    )
                    plan.message = (
                        f"Capability '{capability}' was rejected by "
                        "the automated security policy."
                    )
                    return plan

                continue

            if generate_implementation:
                if not sandbox_image:
                    plan.decision = "quarantine"
                    plan.status = "quarantined"
                    plan.quarantined = True
                    plan.reasons.append(
                        "Generated executable validation requires a digest-pinned sandbox image."
                    )
                    plan.message = (
                        f"Upgrade candidate '{discovery.name}' was quarantined "
                        "because generated code cannot be tested without a pinned sandbox."
                    )
                    return plan

                matching_specification = next(
                    (
                        item for item in plan.specifications
                        if item.capability == capability
                        and item.solution_name == candidate.solution_name
                    ),
                    None,
                )
                if (
                    matching_specification is None
                    or not matching_specification.ready_for_generation
                ):
                    plan.decision = "quarantine"
                    plan.status = "quarantined"
                    plan.quarantined = True
                    plan.reasons.append(
                        "Code generation blocked: the selected solution has no complete, independently verified capability contract."
                    )
                    plan.message = (
                        f"Upgrade candidate '{discovery.name}' was quarantined "
                        "because its capability contract is not generation-ready."
                    )
                    return plan

                generator = self.code_generator or CapabilityCodeGenerator()
                plan.generation_result = generator.generate(
                    matching_specification,
                    research_evidence=research.evidence,
                )
                if not plan.generation_result.success:
                    plan.decision = "quarantine"
                    plan.status = "quarantined"
                    plan.quarantined = True
                    plan.reasons.extend(plan.generation_result.errors)
                    plan.message = (
                        f"Upgrade candidate '{discovery.name}' was quarantined "
                        "because contract-driven code generation did not pass validation."
                    )
                    return plan

                try:
                    artifact_dir = generator.write_artifact(
                        plan.generation_result,
                        generated_artifact_dir,
                    )
                except (OSError, ValueError) as exc:
                    plan.decision = "quarantine"
                    plan.status = "quarantined"
                    plan.quarantined = True
                    plan.reasons.append(
                        f"Generated artifact staging failed: {exc}"
                    )
                    plan.message = (
                        f"Upgrade candidate '{discovery.name}' was quarantined "
                        "because generated source could not be staged safely."
                    )
                    return plan

            if bool(artifact_dir) != bool(sandbox_image):
                plan.decision = "quarantine"
                plan.status = "quarantined"
                plan.quarantined = True
                plan.reasons.append(
                    "Executable artifact validation requires both an artifact directory and a digest-pinned sandbox image."
                )
                plan.message = (
                    f"Upgrade candidate '{discovery.name}' was quarantined "
                    "because isolated validation was not fully configured."
                )
                return plan

            sandbox_result = self.sandbox.validate(
                target=discovery.name,
                artifact_path=artifact_dir,
            )

            plan.sandbox_validation = sandbox_result

            if not sandbox_result.safe:
                plan.decision = "quarantine"
                plan.status = "quarantined"
                plan.quarantined = True
                plan.reasons.extend(sandbox_result.warnings)
                plan.reasons.append(
                    "Sandbox validation failed; activation is prohibited."
                )
                plan.message = (
                    f"Upgrade candidate '{discovery.name}' was quarantined "
                    "after sandbox validation failed."
                )
                return plan

            # Executable artifacts must pass the isolated Docker test runner.
            # Metadata-only provider proposals have no executable artifact;
            # they remain disabled and must not be represented as tested.
            if artifact_dir and sandbox_image:
                isolated_result = self.isolated_sandbox.run_tests(
                    artifact_dir,
                    image=sandbox_image,
                )
                plan.isolated_validation = isolated_result

                if not isolated_result.passed:
                    plan.decision = "quarantine"
                    plan.status = "quarantined"
                    plan.quarantined = True
                    plan.reasons.append(isolated_result.reason)
                    plan.message = (
                        f"Upgrade candidate '{discovery.name}' was quarantined "
                        "because isolated execution tests did not pass."
                    )
                    return plan

                plan.automated_tests_passed = True

                # Preserve the exact tested artifact before registering its
                # version. A persistence failure is a quarantine decision.
                try:
                    plan.artifact_snapshot = self.artifact_store.snapshot(
                        capability,
                        proposed_version,
                        Path(artifact_dir),
                    )
                except (OSError, ValueError) as exc:
                    plan.decision = "quarantine"
                    plan.status = "quarantined"
                    plan.quarantined = True
                    plan.reasons.append(
                        f"Durable artifact snapshot failed: {exc}"
                    )
                    plan.message = (
                        f"Upgrade candidate '{discovery.name}' was quarantined "
                        "because its tested artifact could not be stored safely."
                    )
                    return plan
            else:
                plan.automated_tests_passed = False

            plan.selected_solution = candidate.solution_name

            # -----------------------------------------------------------
            # 7. Version Registration
            # -----------------------------------------------------------
            plan.version = self.versions.register(
                capability,
                proposed_version,
                status="security_verified",
                source=candidate.solution_name,
                artifact_digest=(
                    plan.artifact_snapshot.digest
                    if plan.artifact_snapshot
                    else None
                ),
                artifact_path=(
                    plan.artifact_snapshot.path
                    if plan.artifact_snapshot
                    else None
                ),
                notes=[
                    "Created by UpgradeCoordinator.",
                    "Automated security gate passed.",
                    "Static analysis and malware scanning passed.",
                    (
                        "Isolated execution tests passed."
                        if plan.automated_tests_passed
                        else "No executable artifact was supplied; isolated execution tests remain pending."
                    ),
                    "Human approval and a separately registered executable implementation are still required.",
                    (
                        "Durable artifact snapshot SHA-256: "
                        f"{plan.artifact_snapshot.digest}."
                        if plan.artifact_snapshot
                        else "No executable artifact snapshot was supplied."
                    ),
                    "No untrusted code was executed.",
                ],
            )

            # -----------------------------------------------------------
            # 8. Controlled Capability Activation
            # -----------------------------------------------------------
            activation = self.activator.activate(
                capability,
                candidate.solution_name,
                version=proposed_version,
                security_result=security_result,
            )

            # Registration is a controlled catalog operation, not executable
            # activation. The activator intentionally attaches no implementation.
            plan.status = "implementation_pending"
            plan.decision = "registered_implementation_pending"
            plan.ready_for_activation = False
            plan.activation_result = activation.message

            # An artifact is not eligible for implementation approval until
            # its exact solution/capability contract is generation-ready.
            matching_specification = next(
                (
                    specification
                    for specification in plan.specifications
                    if specification.capability == capability
                    and specification.solution_name == candidate.solution_name
                ),
                None,
            )
            contract_ready = bool(
                matching_specification
                and matching_specification.ready_for_generation
            )

            if plan.artifact_snapshot is not None and contract_ready:
                try:
                    plan.approval_request = self.approvals.create_request(
                        action="register_implementation",
                        target=activation.tool_name,
                        version=proposed_version,
                        artifact_digest=plan.artifact_snapshot.digest,
                        requested_by="upgrade_coordinator",
                        metadata={
                            "capability": capability,
                            "solution_name": candidate.solution_name,
                            "sandbox_image": sandbox_image,
                            "external_domains": list(matching_specification.external_domains),
                            "allowed_endpoints": list(matching_specification.allowed_endpoints),
                            "permissions": list(matching_specification.permissions),
                            "credential_refs": list(matching_specification.credential_refs),
                            "credential_headers": dict(matching_specification.credential_headers),
                            "credential_prefixes": dict(matching_specification.credential_prefixes),
                        },
                    )
                except PermissionError as exc:
                    plan.reasons.append(
                        f"Human approval request unavailable: {exc}"
                    )
                if plan.approval_request is not None:
                    registered_tool = self.registry.get(activation.tool_name)
                    if registered_tool is not None:
                        registered_tool.metadata["approval_request_id"] = (
                            plan.approval_request.request_id
                        )
                        registered_tool.metadata["artifact_digest"] = (
                            plan.artifact_snapshot.digest
                        )
                        registered_tool.metadata["artifact_capability"] = capability
                        registered_tool.metadata["artifact_version"] = proposed_version
                        registered_tool.metadata["artifact_path"] = (
                            plan.artifact_snapshot.path
                        )
                        registered_tool.metadata["external_domains"] = list(
                            matching_specification.external_domains
                        )
                        registered_tool.metadata["allowed_endpoints"] = list(
                            matching_specification.allowed_endpoints
                        )
                        registered_tool.metadata["permissions"] = list(
                            matching_specification.permissions
                        )
                        registered_tool.metadata["credential_refs"] = list(
                            matching_specification.credential_refs
                        )
                        registered_tool.metadata["credential_headers"] = dict(
                            matching_specification.credential_headers
                        )
                        registered_tool.metadata["credential_prefixes"] = dict(
                            matching_specification.credential_prefixes
                        )
                        registered_tool.metadata["sandbox_image"] = sandbox_image
            elif plan.artifact_snapshot is not None:
                plan.reasons.append(
                    "Implementation approval blocked: the matching "
                    "capability contract is missing or not generation-ready."
                )

            plan.reasons.append(
                "All deterministic pre-activation security checks passed."
            )
            plan.reasons.append(
                "Security-verified capability was registered in the controlled tool registry."
            )
            plan.reasons.append(
                "Executable implementation is not registered."
            )
            if not plan.automated_tests_passed:
                plan.reasons.append(
                    "Functional and isolated execution testing remain pending because no executable artifact was supplied."
                )
            plan.reasons.append(
                "Capability remains disabled until explicit human approval and implementation readiness are established."
            )

            plan.message = (
                f"Upgrade security verification completed for '{capability}'. "
                f"Selected solution: {candidate.solution_name}. "
                f"Version {proposed_version} is security_verified and "
                "the capability remains disabled. Explicit human approval and "
                "separate executable implementation registration are still required."
            )

            return plan

        # ---------------------------------------------------------------
        # All candidates failed automated security validation.
        # ---------------------------------------------------------------
        plan.decision = "quarantine"
        plan.status = "quarantined"
        plan.quarantined = True

        if not plan.reasons:
            plan.reasons.append(
                "All discovered candidates failed automated security validation."
            )

        plan.message = (
            f"All upgrade candidates for '{capability}' failed "
            "automated security validation and were quarantined."
        )

        return plan

    def register_approved_request(
        self,
        request_id: str,
        *,
        registered_by: str,
        runtime_image: Optional[str] = None,
    ) -> SandboxedArtifactImplementation:
        """Rehydrate and register an approved artifact from signed ledger metadata."""
        record = self.approvals.get_request(request_id)
        if record is None:
            raise KeyError("Approval request was not found.")
        if (
            record.status != "approved"
            or record.action != "register_implementation"
            or not record.decided_by
        ):
            raise PermissionError("Only an approved implementation-registration request can be registered.")

        signed_metadata = record.metadata
        capability = str(signed_metadata.get("capability") or "").strip().lower()
        solution_name = str(signed_metadata.get("solution_name") or "").strip()
        pinned_image = str(signed_metadata.get("sandbox_image") or "").strip()
        if (
            not capability
            or not solution_name
            or not pinned_image
            or f"{capability}_platform" != record.target
        ):
            raise PermissionError("Signed approval metadata is incomplete or inconsistent.")
        if runtime_image and runtime_image != pinned_image:
            raise PermissionError("Requested runtime image differs from the image tested for this artifact.")

        snapshot = self.artifact_store.verify_snapshot(capability, record.version)
        if snapshot.digest != record.artifact_digest:
            raise PermissionError("The approved artifact snapshot no longer matches its signed digest.")

        tool = self.registry.get(record.target)
        expected_metadata = {
            "solution": solution_name,
            "version": record.version,
            "activation_status": "pending_human_approval",
            "implementation_status": "not_registered",
            "approval_request_id": request_id,
            "artifact_digest": record.artifact_digest,
            "artifact_capability": capability,
            "artifact_version": record.version,
            "artifact_path": snapshot.path,
            "external_domains": list(signed_metadata.get("external_domains") or []),
            "allowed_endpoints": list(signed_metadata.get("allowed_endpoints") or []),
            "permissions": list(signed_metadata.get("permissions") or []),
            "credential_refs": list(signed_metadata.get("credential_refs") or []),
            "credential_headers": dict(signed_metadata.get("credential_headers") or {}),
            "credential_prefixes": dict(signed_metadata.get("credential_prefixes") or {}),
            "sandbox_image": pinned_image,
        }
        if tool is None:
            tool = ToolDefinition(
                name=record.target,
                description=f"Approved generated capability for {capability}.",
                category="platform",
                capabilities=[capability],
                permissions=list(signed_metadata.get("permissions") or []),
                enabled=False,
                requires_approval=True,
                metadata=dict(expected_metadata),
            )
            self.registry.register(tool)
        else:
            for key, value in expected_metadata.items():
                if key in tool.metadata and tool.metadata.get(key) != value:
                    raise PermissionError("The in-memory tool metadata conflicts with the signed approval record.")
                tool.metadata.setdefault(key, value)
            tool.enabled = False
            tool.requires_approval = True

        return self.register_approved_implementation(
            capability,
            version=record.version,
            runtime_image=pinned_image,
            registered_by=registered_by,
        )

    def prepare_rollback(self, capability: str, version: str):
        """Prepare a verified rollback copy; never activate it automatically."""
        return self.artifact_store.prepare_rollback(capability, version)

    def decide_implementation_approval(
        self,
        request_id: str,
        *,
        decision: str,
        decided_by: str,
        reason: str,
        approver_token: str,
    ) -> ApprovalRequest:
        """Record a decision after configured-operator authentication."""
        return self.approvals.decide(
            request_id,
            decision=decision,
            decided_by=decided_by,
            reason=reason,
            approver_token=approver_token,
        )

    def register_approved_implementation(
        self,
        capability: str,
        *,
        version: str,
        runtime_image: str,
        registered_by: str,
    ) -> SandboxedArtifactImplementation:
        """Attach an exact approved snapshot through the restricted sandbox proxy.

        This method is the only coordinator path from an approved ledger record
        to a registered executable wrapper. It never imports generated code.
        """
        normalized_capability = capability.strip().lower()
        normalized_version = version.strip()
        actor = registered_by.strip()
        if not normalized_capability or not normalized_version or not actor:
            raise ValueError("Capability, version, and registering operator are required.")

        tool_name = f"{normalized_capability}_platform"
        tool = self.registry.get(tool_name)
        if tool is None:
            raise ValueError("The approved capability is not registered in the tool catalog.")

        metadata = tool.metadata
        if metadata.get("sandbox_image") != runtime_image:
            raise PermissionError(
                "Runtime image does not match the digest-pinned image tested for this artifact."
            )
        if (
            metadata.get("implementation_status") == "registered"
            or self.executor.has_implementation(tool_name)
        ):
            raise PermissionError("This capability already has a registered implementation.")
        request_id = str(metadata.get("approval_request_id") or "")
        artifact_digest = str(metadata.get("artifact_digest") or "")
        if (
            metadata.get("artifact_capability") != normalized_capability
            or metadata.get("artifact_version") != normalized_version
            or not request_id
            or not artifact_digest
        ):
            raise PermissionError(
                "Tool metadata is not bound to the requested capability artifact."
            )

        if not self.approvals.is_approved_for(
            request_id,
            action="register_implementation",
            target=tool_name,
            version=normalized_version,
            artifact_digest=artifact_digest,
            approved_by=actor,
        ):
            raise PermissionError(
                "A current human approval for this exact artifact and operator is required."
            )

        record = self.approvals.get_request(request_id)
        if record is None or record.decided_by != actor:
            raise PermissionError("The approval record does not match the registering operator.")

        snapshot = self.artifact_store.verify_snapshot(
            normalized_capability,
            normalized_version,
        )
        if snapshot.digest != artifact_digest:
            raise PermissionError("The stored artifact does not match the approved digest.")

        permissions = list(metadata.get("permissions") or [])
        execution_broker = None
        if {"external_read", "external_write"}.intersection(permissions):
            from app.upgrade.execution_broker import CapabilityExecutionBroker

            execution_broker = CapabilityExecutionBroker(
                allowed_domains=list(metadata.get("external_domains") or []),
                allowed_endpoints=list(metadata.get("allowed_endpoints") or []),
                permissions=permissions,
                credential_refs=list(metadata.get("credential_refs") or []),
                credential_headers=dict(metadata.get("credential_headers") or {}),
                credential_prefixes=dict(metadata.get("credential_prefixes") or {}),
            )

        implementation = SandboxedArtifactImplementation(
            tool_name=tool_name,
            capability=normalized_capability,
            version=normalized_version,
            artifact_digest=artifact_digest,
            approval_request_id=request_id,
            image=runtime_image,
            artifact_store=self.artifact_store,
            approval_manager=self.approvals,
            execution_broker=execution_broker,
        )
        approval = ImplementationApproval(
            tool_name=tool_name,
            status="approved",
            approved_by=actor,
            scope="register",
            reason=record.decision_reason,
            approval_request_id=request_id,
            version=normalized_version,
            artifact_digest=artifact_digest,
        )
        self.approvals.mark_registered(
            request_id,
            registered_by=actor,
        )
        self.executor.register_implementation(
            tool_name,
            implementation,
            approval=approval,
        )

        tool.metadata["implementation_status"] = "registered"
        tool.metadata["activation_status"] = "active"
        tool.metadata["registered_by"] = actor
        tool.enabled = True
        tool.requires_approval = True
        return implementation

    @staticmethod
    def _find_discovery(
        discoveries: List[CapabilityDiscovery],
        solution_name: str,
    ) -> Optional[CapabilityDiscovery]:
        """Return the discovery matching a candidate."""

        for discovery in discoveries:
            if discovery.name == solution_name:
                return discovery

        return None


upgrade_coordinator = UpgradeCoordinator()
