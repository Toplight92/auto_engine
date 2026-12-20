from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
from datetime import datetime, timezone


@dataclass
class ClientRequest:
    raw_request: str
    client_name: Optional[str] = None
    source: Optional[str] = None
    submitted_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    # Optional structured records supplied for an analytics request. This
    # payload is transient and must not be copied into persistent project metadata.
    data: Optional[List[Dict[str, Any]]] = None
    # Raw upload content is transient; only parsed records enter analysis.
    data_content: Optional[str | bytes] = None
    data_format: Optional[str] = None
    # Explicit owner selection for external provider accounts; never inferred.
    provider_account_owner: Optional[str] = None


@dataclass
class Requirement:
    name: str
    description: str
    required: bool = True
    confirmed: bool = False
    value: Optional[Any] = None


@dataclass
class Project:
    project_id: str
    client_name: Optional[str] = None
    title: Optional[str] = None
    description: str = ""
    project_type: Optional[str] = None

    requirements: List[Requirement] = field(default_factory=list)

    current_stage: str = "intake"
    status: str = "active"

    architecture: Dict[str, Any] = field(default_factory=dict)
    workflow: Dict[str, Any] = field(default_factory=dict)
    integrations: List[Dict[str, Any]] = field(default_factory=list)

    agent_outputs: Dict[str, Any] = field(default_factory=dict)

    client_updates: List[Dict[str, Any]] = field(default_factory=list)
    approvals: List[Dict[str, Any]] = field(default_factory=list)
    deployment_readiness: Dict[str, Any] = field(default_factory=dict)

    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    updated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    # Custodian-facing immutable registry identifier; appended to preserve
    # positional compatibility for existing Project constructors.
    project_code: Optional[str] = None


@dataclass
class AgentResult:
    agent_name: str
    success: bool
    output: Any = None
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    requires_human_review: bool = False
    next_action: Optional[str] = None


@dataclass
class ClientUpdate:
    project_id: str
    stage: str
    completed: List[str] = field(default_factory=list)
    current_work: List[str] = field(default_factory=list)
    next_steps: List[str] = field(default_factory=list)
    client_message: str = ""
    internal_notes: str = ""


@dataclass
class KnowledgeItem:
    title: str
    category: str
    content: str
    source: Optional[str] = None
    version: Optional[str] = None
    confidence: float = 1.0
    tags: List[str] = field(default_factory=list)
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


@dataclass
class UpgradeReport:
    scan_id: str
    started_at: str
    completed_at: Optional[str] = None

    discoveries: List[Dict[str, Any]] = field(default_factory=list)
    recommended_capabilities: List[str] = field(default_factory=list)
    security_warnings: List[str] = field(default_factory=list)

    approved: bool = False
    applied: bool = False
