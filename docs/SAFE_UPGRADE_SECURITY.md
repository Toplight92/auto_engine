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

Passing static checks, ClamAV, and isolated tests does **not** activate an upgrade. The capability remains disabled until a human approval workflow and a separately registered executable implementation are in place.

The current system does not yet provide a complete generated-code lifecycle, durable artifact snapshots, or automatic rollback to a previous executable version. Production deployment remains disabled. Do not treat a registered proposal as an executable integration.


## Durable artifact versions and rollback preparation

Executable artifacts that pass static inspection, ClamAV, and isolated tests are copied into the local runtime artifact store before their capability version is registered. The default store is `runtime/upgrade_artifacts/`; this directory is local runtime state and must not be committed to source control.

Each immutable snapshot includes a manifest with the capability name, version, creation time, file inventory, per-file SHA-256 hashes, total size, and a digest over the canonical file inventory. The store rejects unsafe capability/version path components, symbolic links, non-regular files, oversized files, excessive file counts, and artifacts that change while being copied. A version cannot be overwritten with different content. Snapshot verification rechecks every file and rejects missing, unexpected, or modified content.

Capability version metadata is also persisted atomically in `runtime/upgrade_versions.json`. Records include the version status and, when an executable artifact was tested, its snapshot digest and stored path. A newly created `VersionManager` reloads and validates this registry; malformed persisted state fails closed rather than being silently discarded.

A rollback request first verifies the selected snapshot and creates a separate staging copy. The request is recorded as `pending_human_approval`. This operation does not replace a live implementation, enable a capability, or bypass the approval boundary. Promotion of a staged rollback remains unavailable until the explicit approval and implementation lifecycle is completed.
