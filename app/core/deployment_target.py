"""Client-owned deployment target contract.

This module validates where a project is intended to be deployed. It does
not connect to providers, handle credentials, provision infrastructure, or
perform production deployment.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from app.core.models import Project


SUPPORTED_TARGET_TYPES = {
    "website",
    "application",
    "automation",
    "source_repository",
    "file_delivery",
}


@dataclass(frozen=True)
class DeploymentTarget:
    """A declared deployment destination controlled by the client."""

    project_id: str
    target_type: str
    provider: str
    target_id: str
    owner_name: str
    owner_account_id: str
    client_controlled: bool
    control_verified: bool
    credential_reference: Optional[str] = None
    region: Optional[str] = None
    # Provider-native IDs are distinct from Auto Engine's local project ID.
    provider_project_id: Optional[str] = None
    environment_id: Optional[str] = None


@dataclass
class DeploymentTargetValidation:
    """Validation result for a client-owned deployment destination."""

    valid: bool
    status: str
    checks: List[str] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    target_type: Optional[str] = None
    provider: Optional[str] = None
    target_id: Optional[str] = None


def validate_deployment_target(
    project: Project,
    target: DeploymentTarget,
) -> DeploymentTargetValidation:
    """Validate target identity and client ownership without deploying."""

    errors: List[str] = []
    checks: List[str] = []

    if target.project_id != project.project_id:
        errors.append("Deployment target belongs to a different project.")
    else:
        checks.append("Project identity matches.")

    if target.target_type not in SUPPORTED_TARGET_TYPES:
        errors.append("Deployment target type is not supported.")
    else:
        checks.append("Deployment target type is supported.")

    if not isinstance(target.provider, str) or not target.provider.strip():
        errors.append("A deployment provider must be specified.")
    else:
        checks.append("Deployment provider is specified.")

    if not isinstance(target.target_id, str) or not target.target_id.strip():
        errors.append("A provider target identifier must be specified.")
    else:
        checks.append("Provider target identifier is specified.")

    expected_owner = (project.client_name or "").strip().casefold()
    actual_owner = (target.owner_name or "").strip().casefold()
    if not expected_owner or actual_owner != expected_owner:
        errors.append("Deployment target ownership does not match the client.")
    else:
        checks.append("Declared owner matches the client.")

    if not isinstance(target.owner_account_id, str) or not target.owner_account_id.strip():
        errors.append("The client-owned provider account ID is required.")
    else:
        checks.append("Client provider account ID is present.")

    if target.client_controlled is not True:
        errors.append("The deployment destination is not declared client-controlled.")
    else:
        checks.append("Destination is declared client-controlled.")

    if target.control_verified is not True:
        errors.append("Client control of the destination has not been verified.")
    else:
        checks.append("Client control is explicitly verified.")

    return DeploymentTargetValidation(
        valid=not errors,
        status="VALIDATED" if not errors else "REJECTED",
        checks=checks,
        errors=errors,
        target_type=target.target_type,
        provider=target.provider,
        target_id=target.target_id,
    )
