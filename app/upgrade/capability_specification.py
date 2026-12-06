"""Validated capability contracts required before implementation generation."""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Dict, List, Optional
from urllib.parse import unquote, urlsplit

from app.upgrade.researcher import CapabilityDiscovery, CapabilityResearchRequest
from app.upgrade.evidence_verifier import CapabilityVerificationResult


_ALLOWED_PERMISSIONS = {"read", "draft", "external_read", "external_write"}
_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


@dataclass(frozen=True)
class ContractField:
    """One explicitly designed input or output field."""

    name: str
    data_type: str
    description: str
    required: bool = True
    sensitive: bool = False


@dataclass(frozen=True)
class CapabilityDesign:
    """Structured design proposal, typically produced by a planning model."""

    purpose: str
    solution_name: str = ""
    inputs: List[ContractField] = field(default_factory=list)
    outputs: List[ContractField] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    external_domains: List[str] = field(default_factory=list)
    allowed_endpoints: List[str] = field(default_factory=list)
    credential_refs: List[str] = field(default_factory=list)
    credential_headers: Dict[str, str] = field(default_factory=dict)
    credential_prefixes: Dict[str, str] = field(default_factory=dict)
    approval_conditions: List[str] = field(default_factory=list)
    acceptance_tests: List[str] = field(default_factory=list)
    rollback_strategy: str = ""
    evidence_sources: List[str] = field(default_factory=list)


@dataclass
class CapabilitySpecification:
    """Auditable implementation contract; not executable code or authorization."""

    capability: str
    solution_name: str
    purpose: str
    required_functions: List[str] = field(default_factory=list)
    constraints: List[str] = field(default_factory=list)
    inputs: List[ContractField] = field(default_factory=list)
    outputs: List[ContractField] = field(default_factory=list)
    dependencies: List[str] = field(default_factory=list)
    permissions: List[str] = field(default_factory=list)
    external_domains: List[str] = field(default_factory=list)
    allowed_endpoints: List[str] = field(default_factory=list)
    credential_refs: List[str] = field(default_factory=list)
    credential_headers: Dict[str, str] = field(default_factory=dict)
    credential_prefixes: Dict[str, str] = field(default_factory=dict)
    approval_conditions: List[str] = field(default_factory=list)
    acceptance_tests: List[str] = field(default_factory=list)
    rollback_strategy: str = ""
    evidence_sources: List[str] = field(default_factory=list)
    validation_errors: List[str] = field(default_factory=list)

    # Original discovery details are retained for auditability.
    discovery_description: str = ""
    solution_type: str = ""
    integration_methods: List[str] = field(default_factory=list)
    security_considerations: List[str] = field(default_factory=list)
    implementation_complexity: str = "unknown"
    requires_external_service: bool = False

    # Verification is an independent gate, not inferred from contract completeness.
    verification_passed: bool = False
    verification_notes: List[str] = field(default_factory=list)
    verification_source: str = ""
    verified_external_domains: List[str] = field(default_factory=list)

    @property
    def ready_for_generation(self) -> bool:
        """Generation requires a complete contract and successful verification."""
        return self.verification_passed and not self.validation_errors

    @property
    def requires_human_approval(self) -> bool:
        return bool({"external_read", "external_write"} & set(self.permissions))


class CapabilitySpecificationBuilder:
    """Validate a proposed design without inventing missing implementation details."""

    name = "capability_specification_builder"

    def build(
        self,
        request: CapabilityResearchRequest,
        discovery: CapabilityDiscovery,
        design: Optional[CapabilityDesign] = None,
        verification: Optional[CapabilityVerificationResult] = None,
    ) -> CapabilitySpecification:
        capability = request.capability.strip().lower()
        errors: List[str] = []

        if not capability or capability not in discovery.capabilities:
            errors.append("Discovery does not explicitly support the requested capability.")
        verification_passed = bool(
            verification is not None
            and verification.verified
            and verification.solution_name == discovery.name
            and verification.capability == capability
        )

        if verification is None or not verification.verified:
            errors.append("Independent evidence verification must pass before implementation generation.")
        elif not verification_passed:
            errors.append("Independent verification evidence is not bound to this solution and capability.")

        if design is None:
            errors.append("No structured capability design was supplied.")
            design = CapabilityDesign(purpose="")

        if not discovery.description.strip():
            errors.append("The discovery must include a concrete solution description.")
        if not discovery.integration_methods:
            errors.append("At least one proposed integration method must be documented.")
        if not discovery.security_considerations:
            errors.append("At least one security consideration must be documented.")
        if not design.purpose.strip():
            errors.append("A concrete capability purpose is required.")
        if design.solution_name and design.solution_name.strip() != discovery.name:
            errors.append("Capability design is bound to a different researched solution.")
        if not request.required_functions:
            errors.append("At least one required function must be specified.")
        if any(not item.strip() for item in request.required_functions):
            errors.append("Required function names cannot be empty.")
        if any(not item.strip() for item in request.constraints):
            errors.append("Constraint entries cannot be empty.")

        for label, fields in (("input", design.inputs), ("output", design.outputs)):
            if not fields:
                errors.append(f"At least one explicit {label} contract field is required.")
            seen = set()
            for item in fields:
                if not _NAME_PATTERN.fullmatch(item.name):
                    errors.append(f"Invalid {label} field name: {item.name!r}.")
                if item.name in seen:
                    errors.append(f"Duplicate {label} field: {item.name}.")
                seen.add(item.name)
                if not item.data_type.strip() or not item.description.strip():
                    errors.append(f"{label.title()} field {item.name!r} needs a type and description.")

        for dependency in design.dependencies:
            if not _NAME_PATTERN.fullmatch(dependency):
                errors.append(f"Invalid dependency name: {dependency!r}.")

        unknown_permissions = sorted(set(design.permissions) - _ALLOWED_PERMISSIONS)
        if unknown_permissions:
            errors.append("Unsupported permission scope(s): " + ", ".join(unknown_permissions) + ".")

        domains = []
        for domain in design.external_domains:
            candidate = domain.strip().lower()
            parsed = urlsplit(candidate if "://" in candidate else f"https://{candidate}")
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username
                or parsed.password
                or parsed.path not in ("", "/")
                or parsed.query
                or parsed.fragment
                or "*" in parsed.hostname
            ):
                errors.append(f"Invalid external domain allowlist entry: {domain!r}.")
            elif parsed.hostname not in domains:
                domains.append(parsed.hostname)

        verified_domains = {
            str(item).strip().lower()
            for item in getattr(verification, "verified_external_domains", [])
            if str(item).strip()
        }
        for domain in domains:
            if domain not in verified_domains:
                errors.append(
                    f"External domain {domain!r} is not independently verified."
                )

        allowed_endpoints = []
        for endpoint in design.allowed_endpoints:
            try:
                parsed_endpoint = urlsplit(str(endpoint).strip())
                endpoint_host = (
                    parsed_endpoint.hostname.lower().rstrip(".").encode("idna").decode("ascii")
                    if parsed_endpoint.hostname else ""
                )
                endpoint_port = parsed_endpoint.port
            except (ValueError, UnicodeError):
                errors.append(f"Invalid HTTPS API endpoint allowlist entry: {endpoint!r}.")
                continue
            endpoint_path = parsed_endpoint.path or ""
            endpoint_segments = endpoint_path.strip("/").split("/") if endpoint_path else []
            valid_segments = bool(endpoint_segments) and all(
                segment not in {"", ".", ".."}
                and bool(re.fullmatch(
                    r"[A-Za-z0-9._~-]+|\{[a-z][a-z0-9_]{0,63}\}",
                    segment,
                ))
                for segment in endpoint_segments
            )
            if (
                parsed_endpoint.scheme.lower() != "https"
                or not endpoint_host
                or parsed_endpoint.username
                or parsed_endpoint.password
                or endpoint_port not in (None, 443)
                or parsed_endpoint.query
                or parsed_endpoint.fragment
                or not endpoint_path.startswith("/")
                or endpoint_path.startswith("//")
                or endpoint_path.endswith("/")
                or not valid_segments
                or "%" in endpoint_path
                or "*" in endpoint_path
            ):
                errors.append(
                    f"Invalid HTTPS API endpoint allowlist entry: {endpoint!r}. "
                    "Use literal path segments and optional {parameter} segments."
                )
            elif endpoint_host not in domains:
                errors.append(
                    f"API endpoint host {endpoint_host!r} is not in the external domain allowlist."
                )
            else:
                normalized_endpoint = f"https://{endpoint_host}{endpoint_path}"
                if normalized_endpoint not in allowed_endpoints:
                    allowed_endpoints.append(normalized_endpoint)

        credential_refs = []
        for reference in design.credential_refs:
            candidate = reference.strip().lower()
            if not _NAME_PATTERN.fullmatch(candidate):
                errors.append(f"Invalid credential reference alias: {reference!r}.")
            elif candidate in credential_refs:
                errors.append(f"Duplicate credential reference alias: {candidate}.")
            else:
                credential_refs.append(candidate)
        if credential_refs and not domains:
            errors.append("Credential references require an explicit external domain allowlist.")

        credential_headers: Dict[str, str] = {}
        for alias, header_name in design.credential_headers.items():
            normalized_alias = str(alias).strip().lower()
            candidate_header = str(header_name).strip()
            if normalized_alias not in credential_refs:
                errors.append(
                    f"Credential header mapping references an undeclared alias: {alias!r}."
                )
            elif (
                not re.fullmatch(r"[A-Za-z][A-Za-z0-9-]{0,63}", candidate_header)
                or candidate_header.lower() in {
                    "cookie", "set-cookie", "host", "proxy-authorization",
                    "connection", "content-length", "transfer-encoding",
                    "proxy-connection", "upgrade", "te", "trailer",
                }
            ):
                errors.append(
                    f"Credential header name is not permitted: {header_name!r}."
                )
            else:
                credential_headers[normalized_alias] = candidate_header

        credential_prefixes: Dict[str, str] = {}
        for alias, prefix in design.credential_prefixes.items():
            normalized_alias = str(alias).strip().lower()
            if normalized_alias not in credential_refs:
                errors.append(
                    f"Credential prefix mapping references an undeclared alias: {alias!r}."
                )
            elif (
                not isinstance(prefix, str)
                or len(prefix) > 64
                or "\r" in prefix
                or "\n" in prefix
            ):
                errors.append(f"Credential prefix is invalid for alias {alias!r}.")
            else:
                credential_prefixes[normalized_alias] = prefix

        needs_account_access = bool({"external_read", "external_write"} & set(design.permissions))
        if needs_account_access and not allowed_endpoints:
            errors.append("External account permissions require explicit HTTPS API endpoint allowlists.")
        if needs_account_access and not domains:
            errors.append("External account permissions require explicit HTTPS domain allowlists.")
        if needs_account_access and not design.approval_conditions:
            errors.append("External account access requires explicit human-approval conditions.")
        if "external_write" in design.permissions and not any(
            any(word in condition.lower() for word in ("write", "publish", "send", "modify", "delete", "purchase"))
            for condition in design.approval_conditions
        ):
            errors.append("External-write permissions require an explicit side-effect approval condition.")

        if not design.acceptance_tests:
            errors.append("At least one measurable acceptance test is required.")
        if not design.rollback_strategy.strip():
            errors.append("A rollback strategy is required.")
        if not design.evidence_sources:
            errors.append("At least one independent research evidence source is required.")
        for source in design.evidence_sources:
            parsed_source = urlsplit(source.strip())
            if (
                parsed_source.scheme != "https"
                or not parsed_source.hostname
                or parsed_source.username
                or parsed_source.password
            ):
                errors.append(f"Evidence source must be an HTTPS URL: {source!r}.")

        return CapabilitySpecification(
            capability=capability,
            solution_name=discovery.name,
            purpose=design.purpose.strip(),
            required_functions=list(request.required_functions),
            constraints=list(request.constraints),
            inputs=list(design.inputs),
            outputs=list(design.outputs),
            dependencies=list(design.dependencies),
            permissions=list(dict.fromkeys(design.permissions)),
            external_domains=domains,
            allowed_endpoints=allowed_endpoints,
            credential_refs=credential_refs,
            credential_headers=credential_headers,
            credential_prefixes=credential_prefixes,
            approval_conditions=list(design.approval_conditions),
            acceptance_tests=list(design.acceptance_tests),
            rollback_strategy=design.rollback_strategy.strip(),
            evidence_sources=list(design.evidence_sources),
            validation_errors=errors,
            discovery_description=discovery.description,
            solution_type=discovery.solution_type,
            integration_methods=list(discovery.integration_methods),
            security_considerations=list(discovery.security_considerations),
            implementation_complexity=discovery.implementation_complexity,
            requires_external_service=discovery.requires_external_service,
            verification_passed=verification_passed,
            verification_notes=list(
                verification.notes if verification is not None else []
            ),
            verification_source=(
                verification.source if verification is not None else ""
            ),
            verified_external_domains=list(
                getattr(verification, "verified_external_domains", [])
                if verification is not None else []
            ),
        )


capability_specification_builder = CapabilitySpecificationBuilder()
