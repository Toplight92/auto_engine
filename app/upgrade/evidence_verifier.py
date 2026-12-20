"""Independent verification boundary for researched capability upgrades."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.upgrade.researcher import CapabilityDiscovery


@dataclass(frozen=True)
class CapabilityVerificationEvidence:
    """Trusted evidence supplied by an independent verification step.

    Research output must never be treated as evidence by itself.
    Every verification field defaults to False.
    """

    solution_name: str
    capability: str

    provenance_verified: bool = False
    security_metadata_verified: bool = False
    integration_method_verified: bool = False
    provider_identity_verified: bool = False

    source: str = ""
    notes: List[str] = field(default_factory=list)
    verified_external_domains: List[str] = field(default_factory=list)


@dataclass(frozen=True)
class CapabilityVerificationResult:
    """Result of binding independent evidence to one discovery."""

    solution_name: str
    capability: str

    provenance_verified: bool
    security_metadata_verified: bool
    integration_method_verified: bool
    provider_identity_verified: bool

    verified: bool
    source: str
    notes: List[str] = field(default_factory=list)
    verified_external_domains: List[str] = field(default_factory=list)


class CapabilityEvidenceVerifier:
    """Validate independently supplied evidence without inventing trust."""

    name = "capability_evidence_verifier"

    @staticmethod
    def verify(
        discovery: CapabilityDiscovery,
        *,
        capability: str,
        evidence: Optional[CapabilityVerificationEvidence] = None,
    ) -> CapabilityVerificationResult:
        """Bind trusted evidence to a discovery.

        No evidence means no verification.

        The verifier never derives verification from researcher metadata.
        Evidence must explicitly identify the same solution and capability
        and must identify its verification source.
        """

        normalized_capability = capability.strip().lower()

        if evidence is None:
            return CapabilityVerificationResult(
                solution_name=discovery.name,
                capability=normalized_capability,
                provenance_verified=False,
                security_metadata_verified=False,
                integration_method_verified=False,
                provider_identity_verified=False,
                verified=False,
                source="",
                notes=[
                    "No independent verification evidence was supplied."
                ],
                verified_external_domains=[],
            )

        evidence_solution = evidence.solution_name.strip()
        evidence_capability = evidence.capability.strip().lower()
        source = evidence.source.strip()

        binding_errors: List[str] = []

        if evidence_solution != discovery.name.strip():
            binding_errors.append(
                "Verification evidence does not match the researched solution."
            )

        if evidence_capability != normalized_capability:
            binding_errors.append(
                "Verification evidence does not match the requested capability."
            )

        if not source:
            binding_errors.append(
                "Verification evidence has no independent source."
            )

        if binding_errors:
            return CapabilityVerificationResult(
                solution_name=discovery.name,
                capability=normalized_capability,
                provenance_verified=False,
                security_metadata_verified=False,
                integration_method_verified=False,
                provider_identity_verified=False,
                verified=False,
                source=source,
                notes=binding_errors,
                verified_external_domains=[],
            )

        provider_verified = (
            not discovery.requires_external_service
            or evidence.provider_identity_verified
        )

        verified = (
            evidence.provenance_verified
            and evidence.security_metadata_verified
            and evidence.integration_method_verified
            and provider_verified
        )

        notes = list(evidence.notes)

        if verified:
            notes.append(
                "Independent verification evidence is bound to the "
                "researched solution and capability."
            )
        else:
            notes.append(
                "Independent verification is incomplete; automatic "
                "approval remains blocked."
            )

        return CapabilityVerificationResult(
            solution_name=discovery.name,
            capability=normalized_capability,
            provenance_verified=evidence.provenance_verified,
            security_metadata_verified=evidence.security_metadata_verified,
            integration_method_verified=evidence.integration_method_verified,
            provider_identity_verified=evidence.provider_identity_verified,
            verified=verified,
            source=source,
            notes=notes,
            verified_external_domains=[
                item.strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0]
                for item in evidence.verified_external_domains
                if isinstance(item, str) and item.strip()
            ],
        )


capability_evidence_verifier = CapabilityEvidenceVerifier()
