"""Railway GraphQL deployment integration with explicit production safeguards.

The client project token is supplied at runtime and is never persisted.
Production deployment is disabled unless the adapter is explicitly enabled
and a project/service/environment-specific approval is supplied.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Protocol
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


RAILWAY_GRAPHQL_ENDPOINT = "https://backboard.railway.com/graphql/v2"


class RailwayApiError(RuntimeError):
    """Sanitized Railway API failure; never includes request headers or token."""


class GraphQLTransport(Protocol):
    def execute(self, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a GraphQL request and return its data object."""


class RailwayGraphQLTransport:
    """Small stdlib GraphQL transport using a client-supplied project token."""

    def __init__(self, project_token: str, timeout: int = 15) -> None:
        if not isinstance(project_token, str) or not project_token.strip():
            raise ValueError("A Railway project token is required.")
        self._project_token = project_token.strip()
        self.timeout = timeout

    def execute(self, query: str, variables: Dict[str, Any]) -> Dict[str, Any]:
        payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
        request = Request(
            RAILWAY_GRAPHQL_ENDPOINT,
            data=payload,
            headers={
                "Project-Access-Token": self._project_token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = response.read()
        except HTTPError as exc:
            # Do not include headers, request bodies, or credentials in errors.
            raise RailwayApiError(
                f"Railway API returned HTTP {exc.code}."
            ) from None
        except (URLError, TimeoutError, OSError):
            raise RailwayApiError("Railway API request failed or timed out.") from None

        try:
            decoded = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise RailwayApiError("Railway API returned an invalid response.") from None

        errors = decoded.get("errors") if isinstance(decoded, dict) else None
        if errors:
            # GraphQL errors can include provider details; keep only a generic message.
            raise RailwayApiError("Railway rejected the GraphQL request.")
        data = decoded.get("data") if isinstance(decoded, dict) else None
        if not isinstance(data, dict):
            raise RailwayApiError("Railway API response did not contain data.")
        return data


@dataclass(frozen=True)
class DeploymentExecutionApproval:
    """Explicit approval for one exact Railway service/environment deployment."""

    project_id: str
    service_id: str
    environment_id: str
    approved_by: str
    approval_reference: str
    approved_at: str
    rollback_deployment_id: Optional[str] = None
    first_deployment_without_rollback_approved: bool = False


@dataclass(frozen=True)
class RailwayDeploymentStatus:
    """Read-only provider status for one deployment."""

    deployment_id: str
    status: str
    created_at: Optional[str] = None

    @property
    def healthy(self) -> bool:
        return self.status.upper() == "SUCCESS"

    @property
    def failed(self) -> bool:
        return self.status.upper() in {"FAILED", "CRASHED"}


@dataclass
class RailwayDeploymentResult:
    """Outcome of a Railway preflight or deployment trigger."""

    status: str
    success: bool
    project_id: str
    service_id: str
    environment_id: str
    message: str
    deployment_id: Optional[str] = None
    rollback_deployment_id: Optional[str] = None
    checks: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    triggered_at: Optional[str] = None


class RailwayDeploymentAdapter:
    """Verify a client-scoped Railway target and optionally trigger deployment."""

    provider = "railway"

    _TOKEN_SCOPE_QUERY = """
    query ProjectTokenScope {
      projectToken { projectId environmentId }
    }
    """
    _SERVICE_QUERY = """
    query ServiceForDeployment($serviceId: String!) {
      service(id: $serviceId) { id projectId }
    }
    """
    _ENVIRONMENTS_QUERY = """
    query ProjectEnvironments($projectId: String!) {
      environments(projectId: $projectId) {
        edges { node { id name } }
      }
    }
    """
    _DEPLOYMENTS_QUERY = """
    query RecentServiceDeployments($input: DeploymentListInput!) {
      deployments(input: $input, first: 20) {
        edges { node { id status } }
      }
    }
    """
    _DEPLOYMENT_STATUS_QUERY = """
    query DeploymentStatus($deploymentId: String!) {
      deployment(id: $deploymentId) { id status createdAt }
    }
    """
    _DEPLOY_MUTATION = """
    mutation DeployClientService($serviceId: String!, $environmentId: String!) {
      serviceInstanceDeployV2(
        serviceId: $serviceId,
        environmentId: $environmentId
      )
    }
    """

    def __init__(
        self,
        transport: GraphQLTransport,
        *,
        production_enabled: bool = False,
    ) -> None:
        self.transport = transport
        self.production_enabled = production_enabled

    @staticmethod
    def _approval_errors(
        approval: Optional[DeploymentExecutionApproval],
        project_id: str,
        service_id: str,
        environment_id: str,
    ) -> list[str]:
        if approval is None:
            return ["Explicit deployment execution approval is required."]
        errors = []
        if approval.project_id != project_id:
            errors.append("Approval project does not match the deployment project.")
        if approval.service_id != service_id:
            errors.append("Approval service does not match the deployment service.")
        if approval.environment_id != environment_id:
            errors.append("Approval environment does not match the deployment environment.")
        if not isinstance(approval.approved_by, str) or not approval.approved_by.strip():
            errors.append("Approval must identify the approving client representative.")
        if not isinstance(approval.approval_reference, str) or not approval.approval_reference.strip():
            errors.append("A traceable approval reference is required.")
        try:
            if not isinstance(approval.approved_at, str):
                raise ValueError("timestamp must be a string")
            approved_at = datetime.fromisoformat(
                approval.approved_at.replace("Z", "+00:00")
            )
            if approved_at.tzinfo is None or approved_at.utcoffset() is None:
                errors.append("Approval timestamp must include a timezone.")
        except (AttributeError, TypeError, ValueError):
            errors.append("Approval timestamp must be a valid ISO-8601 timestamp.")
        if not approval.rollback_deployment_id and not approval.first_deployment_without_rollback_approved:
            errors.append("A rollback deployment or explicit first-deployment risk approval is required.")
        return errors

    def _preflight(
        self,
        project_id: str,
        service_id: str,
        environment_id: str,
    ) -> tuple[list[str], Optional[str]]:
        checks: list[str] = []

        scope_data = self.transport.execute(self._TOKEN_SCOPE_QUERY, {})
        scope = scope_data.get("projectToken") or {}
        if scope.get("projectId") != project_id:
            raise RailwayApiError("Railway project token is not scoped to the requested project.")
        if scope.get("environmentId") != environment_id:
            raise RailwayApiError("Railway project token is not scoped to the requested environment.")
        checks.append("Project token is scoped to the requested project and environment.")

        service_data = self.transport.execute(
            self._SERVICE_QUERY, {"serviceId": service_id}
        )
        service = service_data.get("service")
        if not isinstance(service, dict) or service.get("id") != service_id:
            raise RailwayApiError("The requested Railway service could not be verified.")
        if service.get("projectId") != project_id:
            raise RailwayApiError("Railway service belongs to a different project.")
        checks.append("Railway service belongs to the requested project.")

        env_data = self.transport.execute(
            self._ENVIRONMENTS_QUERY, {"projectId": project_id}
        )
        edges = (env_data.get("environments") or {}).get("edges") or []
        environment_ids = {
            (edge.get("node") or {}).get("id")
            for edge in edges
            if isinstance(edge, dict)
        }
        if environment_id not in environment_ids:
            raise RailwayApiError("Railway environment does not belong to the requested project.")
        checks.append("Railway environment belongs to the requested project.")

        deployment_data = self.transport.execute(
            self._DEPLOYMENTS_QUERY,
            {"input": {"projectId": project_id, "serviceId": service_id}},
        )
        deployment_edges = (
            (deployment_data.get("deployments") or {}).get("edges") or []
        )
        deployment_ids = [
            (edge.get("node") or {}).get("id")
            for edge in deployment_edges
            if isinstance(edge, dict)
        ]
        checks.append("Recent service deployments were inspected.")
        return checks, deployment_ids[0] if deployment_ids else None

    def deploy(
        self,
        *,
        project_id: str,
        service_id: str,
        environment_id: str,
        client_control_verified: bool,
        approval: Optional[DeploymentExecutionApproval] = None,
    ) -> RailwayDeploymentResult:
        """Run preflight, then trigger deployment only when every gate passes.

        production_enabled defaults to False. No credential is accepted in
        this method; the transport owns the short-lived client project token.
        """

        errors = self._approval_errors(
            approval, project_id, service_id, environment_id
        )
        if not client_control_verified:
            errors.append("Client control of the Railway destination is not verified.")
        if not self.production_enabled:
            errors.append("Railway production deployment is disabled in this Auto Engine build.")
        if errors:
            return RailwayDeploymentResult(
                status="BLOCKED",
                success=False,
                project_id=project_id,
                service_id=service_id,
                environment_id=environment_id,
                message="Railway deployment was blocked before contacting the provider.",
                errors=errors,
            )

        try:
            checks, latest_deployment_id = self._preflight(
                project_id, service_id, environment_id
            )
        except RailwayApiError as exc:
            return RailwayDeploymentResult(
                status="PREFLIGHT_FAILED",
                success=False,
                project_id=project_id,
                service_id=service_id,
                environment_id=environment_id,
                message="Railway preflight could not verify the client destination.",
                errors=[str(exc)],
            )

        assert approval is not None
        if approval.rollback_deployment_id:
            if approval.rollback_deployment_id not in self._list_deployment_ids(
                project_id, service_id
            ):
                return RailwayDeploymentResult(
                    status="BLOCKED",
                    success=False,
                    project_id=project_id,
                    service_id=service_id,
                    environment_id=environment_id,
                    message="Railway deployment was blocked because the rollback target was not found for this service.",
                    checks=checks,
                    errors=["Approved rollback deployment does not belong to the requested service or is not in the recent deployment history."],
                )
        elif latest_deployment_id:
            return RailwayDeploymentResult(
                status="BLOCKED",
                success=False,
                project_id=project_id,
                service_id=service_id,
                environment_id=environment_id,
                message="Railway deployment was blocked because an existing deployment requires a verified rollback target.",
                checks=checks,
                errors=["An existing deployment was found; first-deployment no-rollback approval cannot replace a rollback target."],
            )
        elif not approval.first_deployment_without_rollback_approved:
            return RailwayDeploymentResult(
                status="BLOCKED",
                success=False,
                project_id=project_id,
                service_id=service_id,
                environment_id=environment_id,
                message="A rollback plan is required.",
                checks=checks,
                errors=["No rollback target or first-deployment risk approval was supplied."],
            )

        try:
            data = self.transport.execute(
                self._DEPLOY_MUTATION,
                {"serviceId": service_id, "environmentId": environment_id},
            )
        except RailwayApiError as exc:
            return RailwayDeploymentResult(
                status="TRIGGER_FAILED",
                success=False,
                project_id=project_id,
                service_id=service_id,
                environment_id=environment_id,
                message="Railway did not confirm that a deployment was triggered.",
                checks=checks,
                errors=[str(exc)],
            )

        deployment_id = data.get("serviceInstanceDeployV2")
        if not isinstance(deployment_id, str) or not deployment_id.strip():
            return RailwayDeploymentResult(
                status="TRIGGER_UNCONFIRMED",
                success=False,
                project_id=project_id,
                service_id=service_id,
                environment_id=environment_id,
                message="Railway returned no deployment identifier; deployment is not confirmed.",
                checks=checks,
                errors=["Provider response did not include a deployment ID."],
            )

        return RailwayDeploymentResult(
            status="DEPLOYMENT_TRIGGERED",
            success=True,
            project_id=project_id,
            service_id=service_id,
            environment_id=environment_id,
            message="Railway confirmed a deployment trigger. Runtime health and client independence are not yet verified.",
            deployment_id=deployment_id,
            rollback_deployment_id=approval.rollback_deployment_id or latest_deployment_id,
            checks=checks,
            triggered_at=datetime.now(timezone.utc).isoformat(),
        )

    def get_deployment_status(
        self,
        deployment_id: str,
    ) -> RailwayDeploymentStatus:
        """Read the current provider status for a previously triggered deployment."""

        if not isinstance(deployment_id, str) or not deployment_id.strip():
            raise ValueError("A deployment ID is required for status verification.")
        try:
            data = self.transport.execute(
                self._DEPLOYMENT_STATUS_QUERY,
                {"deploymentId": deployment_id},
            )
        except RailwayApiError:
            raise
        deployment = data.get("deployment")
        if not isinstance(deployment, dict) or deployment.get("id") != deployment_id:
            raise RailwayApiError("Railway did not return the requested deployment.")
        status = deployment.get("status")
        if not isinstance(status, str) or not status.strip():
            raise RailwayApiError("Railway deployment status was missing.")
        created_at = deployment.get("createdAt")
        return RailwayDeploymentStatus(
            deployment_id=deployment_id,
            status=status,
            created_at=created_at if isinstance(created_at, str) else None,
        )

    def _list_deployment_ids(self, project_id: str, service_id: str) -> list[str]:
        data = self.transport.execute(
            self._DEPLOYMENTS_QUERY,
            {"input": {"projectId": project_id, "serviceId": service_id}},
        )
        edges = (data.get("deployments") or {}).get("edges") or []
        return [
            node["id"]
            for edge in edges
            if isinstance(edge, dict)
            for node in [edge.get("node") or {}]
            if isinstance(node.get("id"), str)
        ]
