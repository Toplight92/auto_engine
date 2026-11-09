# Safe Capability Upgrade Security

## Current upgrade boundary

Auto Engine may research a missing capability and prepare a proposal. Research output is untrusted and is not treated as independent provider or code evidence.

A metadata-only proposal has no executable artifact. It may be recorded in the tool registry only in a disabled state with `pending_human_approval`. Automated security checks are not human approval.

## Executable artifact checks

When an executable Python artifact directory is supplied to `UpgradeCoordinator.plan_upgrade`, both `artifact_dir` and `sandbox_image` are required.

The static validator:

1. Requires the artifact path to exist and resolve safely.
2. Reads bounded Python source (maximum 500 Python files and 10 MB total).
3. Checks prohibited execution patterns and restricted imports.
4. Requires `clamscan` (ClamAV) and recursively scans the artifact directory.
5. Quarantines the artifact if ClamAV is missing, detects malware, errors, or times out.

Install and maintain ClamAV on the Auto Engine host using the operating system's trusted package manager. Keep its virus definitions current. Auto Engine does not download or install antivirus software automatically.

## Isolated functional tests

The isolated runner requires Docker and a locally cached image referenced by an immutable SHA-256 digest. The image must contain Python and pytest. The runner never pulls an image automatically.

Tests run with:

- Network disabled.
- Read-only artifact mount.
- No Linux capabilities and no-new-privileges.
- An unprivileged container user.
- CPU, memory, process-count, and execution-time limits.
- No host environment variables or Docker socket passed into the container.

A missing image, Docker failure, timeout, or failing test keeps the artifact quarantined. The image digest and its provenance must be reviewed and trusted before it is made available locally.

## Activation remains manual

Passing static checks, ClamAV, and isolated tests does **not** itself authorize activation. The coordinator creates a pending, digest-bound approval request only after the generated artifact has passed validation and has been snapshotted.

After a human decision, the explicit `register_approved_implementation` path verifies the approval ledger, operator identity, artifact version, and snapshot digest before attaching the `SandboxedArtifactImplementation` proxy. Only then is the tool enabled, and `requires_approval` remains true so each execution still needs a separate human `ToolApproval`. Recording an approval through the local API does not automatically register or activate the implementation; the trusted coordinator path must be invoked.


## Durable artifact versions and rollback preparation

Executable artifacts that pass static inspection, ClamAV, and isolated tests are copied into the local runtime artifact store before their capability version is registered. The default store is `runtime/upgrade_artifacts/`; this directory is local runtime state and must not be committed to source control.

Each immutable snapshot includes a manifest with the capability name, version, creation time, file inventory, per-file SHA-256 hashes, total size, and a digest over the canonical file inventory. The store rejects unsafe capability/version path components, symbolic links, non-regular files, oversized files, excessive file counts, and artifacts that change while being copied. A version cannot be overwritten with different content. Snapshot verification rechecks every file and rejects missing, unexpected, or modified content.

Capability version metadata is also persisted atomically in `runtime/upgrade_versions.json`. Records include the version status and, when an executable artifact was tested, its snapshot digest and stored path. A newly created `VersionManager` reloads and validates this registry; malformed persisted state fails closed rather than being silently discarded.

A rollback request first verifies the selected snapshot and creates a separate staging copy. The request is recorded as `pending_human_approval`. This operation does not replace a live implementation, enable a capability, or bypass the approval boundary. Promotion of a staged rollback remains unavailable until the explicit approval and implementation lifecycle is completed.


## Durable human approval requests

When a concrete executable artifact has passed static inspection, malware scanning, isolated tests, and durable snapshot storage, the coordinator creates a pending approval request. The request is bound to the exact tool target, version, action, and SHA-256 artifact digest. The request ID is recorded in the registered tool metadata for traceability.

Approval requests are persisted atomically in `runtime/upgrade_approvals.json`, expire after 24 hours by default, and permit only one decision. Each record is HMAC-SHA256 signed with the configured approval secret; modified or unsigned records fail closed when the ledger is loaded. Approved and rejected decisions record the approver label, timestamp, and reason. A decision cannot be replayed or reused for a different action, target, version, or artifact digest. Metadata-only proposals do not receive executable-implementation approval requests.

**Authentication boundary:** approval decisions require both `AUTO_ENGINE_APPROVER_TOKEN` and `AUTO_ENGINE_APPROVER_ID` to be configured. The supplied token is compared in constant time and the claimed approver ID must match the configured operator. If either setting is absent, new approval requests and approval decisions fail closed; the coordinator may keep the proposal disabled without issuing a request. The secret must be supplied through the deployment's secret-management mechanism and must never be committed to source control or exposed to the model. This is a single-operator credential boundary, not a full user/account identity provider; a trusted authenticated UI/API still needs to be built and connected.


The tool executor now checks the durable approval ledger before attaching an implementation to a generated capability or replacing an implementation marked as protected. A caller-supplied approval object without a matching persisted, approved request is rejected. The approval must match the target tool, action, version, and artifact digest.

Artifact-to-callable provenance is now enforced by the sandbox proxy: the coordinator constructs the wrapper from the exact approved snapshot metadata, the executor accepts only that wrapper for generated capabilities, and the wrapper rechecks the approval ledger and snapshot digest before every invocation. Generated Python is never imported into the Auto Engine host process.

The approval interface is still a single-operator local boundary based on the configured bearer token and operator ID. A multi-user identity provider, role management, and a user-facing registration/activation workflow remain separate product work; do not expose the local plain-HTTP approval API beyond loopback.


## Contract-driven code generation

When `generate_implementation=True` is requested, the coordinator selects the exact solution contract and requires it to be generation-ready, including independent verification. The code generator receives the capability contract and approved research references, then returns an entrypoint and a pytest test file.

Generated source is parsed and statically checked before it is written. The checks require `handle(**kwargs)`, every required function, test coverage that imports the generated entrypoint, and (for external capabilities) a host-broker call in a required function. Imports are restricted to a small standard-library allowlist; module-level executable statements, decorators, reflective dunder access, dynamic imports, filesystem access, subprocesses, sockets, and credential access are rejected. Source is never imported or executed on the host. Files are written only into an existing, empty staging directory, then go through static inspection, ClamAV, isolated pytest, and immutable snapshotting.

## Host-mediated external request broker

Generated containers retain `--network=none`. For contracts with external permissions, the host mounts a per-invocation Unix-domain socket into the container. The generated entrypoint receives only a narrow `host_request` callable; it cannot access the broker's socket object or host credentials directly.

The broker enforces all of the following:

- HTTPS on port 443 only, with exact verified hostnames and exact HTTPS API route templates from the capability contract. Templates may contain named single-segment parameters such as `/v1/files/{file_key}`; wildcards, trailing slashes, query strings, and fragments are rejected.
- DNS resolution rejects private, loopback, link-local, reserved, multicast, and unspecified addresses; the TCP connection is pinned to the validated public IP while TLS verifies the original hostname.
- `GET` and `HEAD` require `external_read`. `POST`, `PUT`, `PATCH`, and `DELETE` require `external_write` and a valid per-execution human approval.
- Redirects are not followed automatically. A redirect target must be submitted as a new request and pass the same host and endpoint checks.
- Generated code cannot supply Authorization, Cookie, API-key, token, or other authentication headers. Credential aliases in the contract are resolved only by the host from environment variables named `AUTO_ENGINE_CREDENTIAL_<ALIAS>`; the secret is injected into the outbound request and never sent into the container.
- Request bodies are limited to 64 KB, responses to 1 MB, each invocation to 20 broker requests, and network requests to a bounded timeout.

Credential aliases are identifiers, not secrets. Configure the matching environment variables through the deployment's secret-management mechanism. Never put credential values in prompts, capability contracts, generated files, or source control. A capability must declare exact domains, endpoint route templates, permission scopes, and any credential aliases before it can be generated and approved.

## Sandboxed approved implementation runtime

Generated capability source is not imported into the Auto Engine host process. The executor accepts only a `SandboxedArtifactImplementation` proxy for generated capabilities. The proxy rechecks the approval record and verifies the immutable artifact snapshot and digest before every invocation. It then runs the artifact's `auto_engine_entrypoint.py` inside the locally cached, digest-pinned Docker image.

The container uses no network, a read-only root filesystem and artifact mount, no Linux capabilities, no-new-privileges, an unprivileged UID, PID/memory/CPU limits, a bounded timeout, and a small writable temporary filesystem. No host environment variables or credentials are passed into the container. The entrypoint must expose `handle(**kwargs)` and accept/return JSON-compatible values. External network integrations must use a separately reviewed and permissioned bridge; the generated container receives no direct network access.

Snapshots are readable by the unprivileged container user. Their immutability is enforced by the version store and verified SHA-256 manifest rather than relying on host file permissions alone. The capability is enabled only after the exact approved snapshot is registered through the coordinator. The tool still requires a separate human approval for every execution. The runtime does not perform general production deployment or bypass the tool approval policy.


## Local approval API

The approval review interface is available as a standard-library HTTP server:

    python -m app.api.approval_server

It binds to `127.0.0.1:8765` only. The API provides:

- `GET /health` — local service health.
- `GET /approvals?status=pending` — list pending requests.
- `POST /approvals/{request_id}/decision` — record an approval or rejection using JSON fields `decision` and `reason`.

Approval listing and decisions require `Authorization: Bearer <AUTO_ENGINE_APPROVER_TOKEN>`. The operator ID is taken from `AUTO_ENGINE_APPROVER_ID`; clients cannot choose an arbitrary approver identity. The API never returns the ledger's HMAC signatures and does not log authorization headers or request bodies. Request bodies are size-limited, and responses are marked no-store.

The server refuses non-loopback bind addresses. Do not expose this plain-HTTP endpoint directly to a network. Remote administration requires a separately reviewed TLS reverse proxy and authentication boundary. Recording an approval does not enable a capability or bypass the sandboxed implementation runtime.


The local command-line reviewer uses the same loopback API and reads the bearer token from `AUTO_ENGINE_APPROVER_TOKEN`:

    python -m app.api.approval_cli list
    python -m app.api.approval_cli approve <request_id> --reason "Reviewed the exact artifact."
    python -m app.api.approval_cli reject <request_id> --reason "Explain why this upgrade is not accepted."

The CLI never accepts the secret as a command-line argument and does not print it. Run the approval server in a separate local terminal session.
