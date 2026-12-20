# Independent Client Product Delivery Contract

## The builder-and-handover principle

Auto Engine is the engineering contractor. The client commissions a result; Auto Engine designs, builds, verifies, packages or deploys it, hands it over, and returns to its engineering workspace. The client must be able to use and operate the delivered result without Auto Engine running, remaining connected, or supplying a background service.

**Auto Engine builds the product. The client owns and operates the delivered product. Auto Engine remains available to build the next client's product.**

The delivered product is not a remote feature of Auto Engine. It is a separate client-owned deliverable with its own files or source, runtime, data, configuration, integrations, credentials, hosting, scheduled work, monitoring, and backups as applicable.

## What Auto Engine may deliver

The delivery form is selected from the actual requirements, not forced into one application shape.

- **Data analytics:** cleaned datasets, SQL analysis, reproducible analysis scripts, spreadsheets, reports, KPI packs, visual dashboards, or a hosted analytics application.
- **Web and software products:** websites, web applications, dashboards, portals, APIs, internal tools, mobile-ready experiences, and their deployment assets.
- **Automation and integrations:** standalone workflows, scheduled jobs, business process automation, API integrations, CRM-connected workflows, notifications, and operational handover instructions.
- **Prompt and AI engineering:** tested prompt libraries, structured prompt workflows, evaluation sets, agent configurations, and deployable AI-enabled tools where the required model/provider access is available.
- **Design and creative work:** graphics, brand assets, UI/UX files, design systems, interior concepts, floor plans, renderings, specifications, bills of materials, and presentation packages where supported tools and inputs are available.
- **Knowledge and business deliverables:** research, documentation, operating procedures, decision reports, and other requested files.

A deliverable may be a file package, a source-code repository, a hosted product, a client-operated workflow, or a combination. A design image or report is handed over as an artifact; a web application or automation is handed over with its independent runtime and operating instructions.

## Required engineering lifecycle

1. **Commission and intake** — capture the client's goal, users, constraints, acceptance criteria, budget/hosting limits, data, integrations, and preferred delivery form.
2. **Scope and capability assessment** — break the request into work packages; identify the specialist agents, tools, provider access, and external services required. Distinguish verified capabilities from simulated, unavailable, or credential-blocked ones.
3. **Capability acquisition when needed** — research missing capabilities, implement or configure them through the controlled upgrade process, test them in isolation, and obtain required human approvals. Never present a planned capability as an available one.
4. **Design and build** — produce the actual client-specific deliverables, not just a generic scaffold. Keep client data, secrets, files, and project state separated from other clients.
5. **Independent quality assurance** — test against the agreed acceptance criteria. Verify functionality, data correctness, usability, security, deployment, and recovery as relevant. Failed checks block handover or are clearly recorded as accepted limitations.
6. **Package or deploy** — provide the files/repository or deploy into an account/runtime controlled by the client. Provision separate storage, database, services, secrets, domains, scheduler, and monitoring when the product requires them.
7. **Handover** — provide the deliverables, access/ownership transfer, setup and operating instructions, environment/configuration inventory, integration details, backup/restore instructions, known limitations, and acceptance evidence. Secrets must be transferred through an approved secret-sharing or account-invitation process, never embedded in source or ordinary reports.
8. **Independence test** — stop or disconnect Auto Engine and verify that the client can still access and operate the product, including its APIs, dashboards, scheduled jobs, persistence, and essential integrations. If this test is not performed, the handover must say so and must not claim proven independence.
9. **Close and return to engineering** — record the handover and version, close the build engagement, and release Auto Engine to accept another project.

## Independence and ownership rules

- No delivered product may require the Auto Engine process, its local database, its scheduler, its agent memory, or its credentials to remain running after handover.
- Client runtime resources and secrets are provisioned per client and are not shared accidentally across projects.
- Client data and artifacts are not mixed with another client's workspace.
- A hosted product runs in the client's hosting/account where possible, or in a clearly identified separately managed hosting arrangement agreed with the client.
- A file-only deliverable must be complete and usable in the format promised; it must not be described as a hosted or continuously running service.
- Provider-dependent features work only after the client's provider account, authorization, and configuration are supplied and verified.
- Human approval remains required for consequential external actions, purchases, account changes, public releases, and other configured approval gates.

## Maintenance is a separate engagement

After handover, Auto Engine does not continuously operate the client's product by default. If the client requests maintenance, Auto Engine receives an authorized maintenance request, obtains the current product version and relevant access, diagnoses the issue, prepares a scoped change, tests it, deploys or packages the update, verifies it, and hands it back. The client's independent runtime remains the source of truth. Maintenance access should be time-limited, least-privilege, logged, and revoked or rotated when the work is complete.

## Delivery states (must not be conflated)

- `planned`: requirements and intended solution recorded.
- `building`: implementation is in progress.
- `built`: client-specific artifacts exist.
- `qa_passed`: agreed checks passed and evidence is recorded.
- `packaged`: deliverables are assembled for handover.
- `deployed`: the product has been deployed to the agreed target.
- `handed_over`: ownership/access and operating materials have been transferred.
- `independence_verified`: operation was tested while Auto Engine was stopped or disconnected.
- `maintenance`: a separate authorized maintenance engagement is active.

A generated scaffold is not a built product. A successful build is not a successful deployment. A deployment is not a handover. A handover is not proof of independence unless the independence test passes.

## Implementation roadmap and acceptance gates

This contract defines the target architecture; it does not claim every stage is already implemented. Build toward it in this order:

1. **Delivery contract and state model:** represent work packages, artifacts, environments, owners, acceptance checks, deployment state, handover state, and maintenance history in project records.
2. **Artifact production and export:** make every specialist agent return concrete, versioned artifacts with manifests, checksums, formats, and clear delivery instructions.
3. **Deployment adapters:** implement explicit adapters for supported hosting/runtime targets; provision client-owned resources and never silently fall back to Auto Engine's own runtime.
4. **Client runtime lifecycle:** create, configure, start, stop, inspect, update, back up, restore, and retire isolated client runtimes.
5. **Handover bundle:** generate a client-facing package with artifacts, access transfer steps, operations guide, environment inventory, backup/recovery guide, limitations, and QA evidence.
6. **Independence verification:** run automated acceptance tests after Auto Engine is stopped/disconnected; include API/UI checks, background jobs, scheduled work, persistence, restart, and backup restoration where applicable.
7. **Maintenance workflow:** accept a new authorized request against a handed-over version, apply a controlled change, run regression tests, and return the updated product.

The first real end-to-end demonstration must build one representative client product, deploy it outside Auto Engine, hand it over, stop Auto Engine, and prove that the client product still works. Repeat this for materially different delivery types before making broad claims about all capability groups.

## Current implementation status

The repository has project orchestration, specialist agents, capability readiness checks, analytics and workflow components, a client runtime manifest, and a generated standalone runtime scaffold.

The first artifact-export foundation is now implemented:

- The orchestrator collects actual structured outputs from the general, UI/UX, digital-marketing, and interior-design delivery paths.
- Exported outputs are written into a new, timestamped project delivery directory; existing delivery directories are not intentionally overwritten.
- A manifest records each exported file's name, byte size, and SHA-256 checksum.
- Recognized credential/secret fields are redacted during JSON serialization.
- The export location and file list are recorded in the pipeline result and delivery package.
- Delivery artifact lists are based on supplied outputs rather than checklist items.
- Each delivery manifest carries both the internal storage `project_id` and the immutable, Custodian-facing `project_code` from the saved project record. These identifiers are kept distinct from per-file SHA-256 checksums.
- The package writer verifies the staged package and final published directory against the manifest before reporting export success. Verification checks project identity, exact directory contents, safe unique filenames, file sizes, and SHA-256 checksums; modified, missing, symlinked, or unexpected files fail closed. This verifies package integrity only, not client acceptance, deployment, ownership transfer, or independent operation. The manifest is not digitally signed: SHA-256 detects file changes relative to a trusted manifest, but cannot prove authenticity if an attacker can replace both the artifact and its manifest. A future signed delivery receipt or trusted external registry is required for adversarial tamper evidence.

This is an initial structured JSON export, not yet a complete multi-format artifact system. It does not yet package binary design assets, native Figma/CAD project files, spreadsheet workbooks, or a source-code repository unless those are separately produced and supported by a future exporter. A successful export proves only that the listed files were written; it does not prove client acceptance, deployment, ownership transfer, or independent operation.

A client-owned deployment target contract and dry-run validation path have also been added. The target contract supports websites, applications, independent automations, client-controlled source repositories, and file delivery. When a target is supplied to the deployment executor, it checks project association, supported target type, provider and target identifiers, declared client ownership, client account identity, and explicit client-control verification. Target validation evidence is included in deployment results and persistent audit records.

This remains validation and simulation only. No provider adapter currently provisions or deploys a real product. Production execution remains disabled, and a passing target validation must not be described as a deployment or proof of client ownership beyond the declared and verified inputs.

The generated runtime scaffold's business task handler is intentionally unimplemented and its generator is not proof of a deployed client product. Client-owned deployment provisioning, complete multi-format handover, ownership transfer, and end-to-end independence verification remain future implementation and test work. Capability availability must continue to be assessed per request and per provider configuration.

A provider adapter contract and first Railway-specific planning adapter are now present. The Railway adapter accepts only website/application targets, requires the existing client-target validation to pass, and produces a provider-specific configuration checklist covering the client-owned project/service, approved source repository, build/start settings, health checks, secret references, and rollback. It is deliberately non-executable: it makes no Railway API calls, does not read or store credentials, and cannot provision or deploy. Its output is a deployment plan, not deployment evidence. Real Railway execution still requires a separately reviewed provider integration, secure client credential flow, explicit deployment approval, rollback controls, and integration tests.

A guarded Railway GraphQL execution adapter has now been added in `app/core/railway_deployment.py`. It uses Railway's project-scoped token header, verifies that the token is scoped to the requested project and environment, verifies that the service belongs to that project, confirms that the environment belongs to the project, and checks the service's recent deployment history. The token is injected into the transport at runtime and is not written to project records or deployment results.

The adapter remains disabled by default. Even when explicitly enabled by configuration, it requires client-control verification and an approval tied to the exact project, service, and environment. Approval must identify the approver, a traceable approval reference, and a timezone-aware timestamp. Existing services require a rollback deployment belonging to that service; a first deployment requires explicit acknowledgement that no rollback target exists. The adapter reports `DEPLOYMENT_TRIGGERED` only when Railway returns a deployment identifier. The main `DeploymentExecutor` can now dispatch to an injected Railway adapter when explicitly constructed with `dry_run=False`, supplied a validated Railway target (including provider project and environment IDs), and given the exact `DeploymentExecutionApproval`. The default executor and orchestrator remain dry-run. The orchestrator now accepts an explicitly constructed deployment executor and passes a per-project target and execution approval from `run_engineering_pipeline` into it. This is the only route for a caller that deliberately configures a Railway adapter and client-scoped credential transport; ordinary pipeline runs remain simulated. The executor records provider deployment, rollback, environment, and trigger metadata in its result, which the existing deployment audit persists; it does not store provider tokens. After a trigger, the orchestrator performs a read-only Railway deployment-status lookup. A `SUCCESS` status is recorded as `DEPLOYMENT_HEALTHY`; in-progress states remain `DEPLOYMENT_PENDING`; `FAILED` or `CRASHED` become `DEPLOYMENT_FAILED`; and a failed status lookup becomes `VERIFICATION_UNAVAILABLE`. The status and health-verification flag are persisted in the audit record. A healthy provider deployment is still not client acceptance, handover, or independence proof, and does not by itself promote the project to `deployed`.

## Independent operation verification implementation

The repository now includes `app/core/client_independence.py`. It provides an
injected runtime-probe contract and an evidence-gated verifier. The verifier
requires a recorded handover, checks that Auto Engine is disconnected, probes
runtime health and a client operation, and checks persistence after restart.
Hosted applications and automations additionally require scheduled-work and
essential-integration probes. Any failed or unavailable probe blocks the
`independence_verified` state.

The orchestrator exposes `verify_client_independence(project_id)`. It refuses
to run when no runtime probe adapter has been configured. The current tests use
a fake adapter to validate orchestration, failure handling, and persistence;
they do not connect to a live client runtime or prove that a real Auto Engine
process has been stopped. A production adapter must perform those checks
against the client's actual runtime, outside Auto Engine's own process and
credentials, before independence can be claimed.

The verifier records probe names, pass/fail outcomes, and sanitized error
types, not credentials or secret values. A failed attempt remains handed over
but does not advance the project to `independence_verified`.


### External verification attestation boundary

A further trust boundary is now represented by
`app/core/external_independence_report.py`. It imports a report produced by
an independent verification runner after Auto Engine has been stopped. The
report must be signed by a key whose private half is held outside Auto Engine;
Auto Engine receives only the report and a public-key signature-verification
callback. The importer binds the report to the project and recorded ownership
handover, requires an explicit stopped-engine claim, a client runtime ID,
a fresh timezone-aware timestamp, a nonce, and all delivery-mode-specific
checks. Repeated nonces are rejected for the same project's latest imported
report. A failed product probe is recorded as not verified rather than
promoted to independence.

Tests for this importer use a fake signature verifier. They validate the
report contract and rejection paths only; they do not provide cryptographic
assurance, operate a real external supervisor, stop Auto Engine, or probe a
live client runtime. The independent runner, asymmetric signature/key
provisioning, cross-project replay protection, and real provider/runtime probes
remain to be implemented and exercised before this stage is production-ready.


### External independence runner (hosted applications and automations)

The first external runner is available at
`app/core/client_independence_runner.py`. It is intended to run on a dedicated
verification machine that is not the Auto Engine host. It supports
`hosted_application` and `automation` delivery modes using SSH-controlled
Linux systemd and Docker Compose targets.

The runner requires separate SSH access definitions for the Auto Engine host
and the client runtime host. It stops the configured Auto Engine systemd
service, confirms that systemd reports it inactive, and only then begins
client probes. It checks the client health endpoint, executes a client
canary operation, writes a unique persistence marker, restarts the client API
container, and reads the marker back. Hosted applications and automations
also require a scheduled-work endpoint and one or more essential-integration
health endpoints. Configure the scheduled-work endpoint so it returns the
expected status only after a real scheduled canary has completed; a generic
HTTP 200 is not sufficient evidence of scheduled execution.

The runner intentionally leaves Auto Engine stopped. It does not restart the
engineering service. A human operator or separate infrastructure supervisor
must decide when it is safe to start Auto Engine again. If stopping or
confirming the stopped state fails, the runner aborts and issues no report.
If product probes fail after shutdown, it signs a failure report so the
importer can record `INDEPENDENCE_NOT_VERIFIED`.

#### Key generation

Generate an Ed25519 key pair on the independent verification machine:

```bash
openssl genpkey -algorithm ED25519 -out independence-private.pem
openssl pkey -in independence-private.pem -pubout -out independence-public.pem
chmod 600 independence-private.pem
```

The private key must remain on the independent verifier and must never be
copied to the Auto Engine host, repository, client product, or report. Copy
only the public key to the trusted Auto Engine import environment through the
organization's approved secret/configuration process.

Install the project dependencies on the verifier host, then create a
configuration file outside the repository. The following is the required
shape; replace every placeholder with the actual client-specific endpoint,
service, host, SSH identity, and generated handover reference:

```json
{
  "project_id": "CLIENT-PROJECT-ID",
  "project_code": "AE-2026-000001",
  "handover_reference": "GENERATED-HANDOVER-REFERENCE",
  "runtime_id": "CLIENT-RUNTIME-ID",
  "delivery_mode": "hosted_application",
  "signing_private_key_file": "/secure/keys/independence-private.pem",
  "ssh": {
    "auto_engine": {
      "host": "engine-operator@ENGINE-HOST",
      "identity_file": "/secure/ssh/engine",
      "known_hosts_file": "/secure/ssh/known_hosts",
      "service": "auto-engine.service"
    },
    "client_runtime": {
      "host": "client-operator@CLIENT-HOST",
      "identity_file": "/secure/ssh/client",
      "known_hosts_file": "/secure/ssh/known_hosts",
      "compose_file": "/srv/client-product/docker-compose.yml",
      "service": "api"
    }
  },
  "runtime": {
    "health_url": "https://client.example/health",
    "health_expected_status": 200,
    "token_env": "CLIENT_RUNTIME_TEST_TOKEN",
    "operation": {
      "method": "POST",
      "url": "https://client.example/api/independence-canary",
      "json_body": {"operation": "verify-client-operation"},
      "expected_status": 200
    },
    "persistence": {
      "write_url": "https://client.example/api/test-records",
      "write_method": "POST",
      "write_json_body": {"purpose": "independence-verification"},
      "write_expected_status": 201,
      "record_id_field": "id",
      "nonce_field": "verification_nonce",
      "read_url_template": "https://client.example/api/test-records/{record_id}",
      "read_method": "GET",
      "read_expected_status": 200
    },
    "scheduled_work": {
      "method": "GET",
      "url": "https://client.example/api/verification/scheduled-canary",
      "expected_status": 200
    },
    "essential_integrations": [
      {
        "method": "GET",
        "url": "https://client.example/api/integrations/health",
        "expected_status": 200
      }
    ]
  }
}
```

The client application must implement the canary and test-record endpoints
safely. Use a dedicated test record namespace and ensure the canary cannot
trigger a real payment, message blast, destructive write, or other production
side effect. The runtime API token is read from the verifier host environment
and is never written to the report.

Run from the checked-out repository on the verifier machine:

```bash
python -m pip install -r requirements.txt
python -m app.core.client_independence_runner --config /secure/config/client-verification.json --output /secure/reports/client-independence.json
```

The runner configuration must include the project's immutable `project_code` (`AE-YYYY-NNNNNN`) alongside the internal `project_id`. The signed report carries both values; the importer requires the report code to match the saved project, its handover record, and the exported artifact evidence. The code is the project's permanent Custodian-facing identity, while SHA-256 remains a per-file integrity fingerprint.

The report is signed with Ed25519. After the verifier has completed and the
operator has deliberately restarted Auto Engine, import the report using
`verify_report_signature(report, public_key_pem)` as the trusted signature
callback to `Orchestrator.verify_client_independence(project_id, report,
signature_verifier)`. The importer binds the report to the generated
handover reference, checks its freshness and unique nonce, and validates
the required checks. The trusted callback can be constructed as:

```python
from pathlib import Path
from app.core.independence_signatures import verify_report_signature

public_key_pem = Path("/secure/config/independence-public.pem").read_bytes()
signature_verifier = lambda report: verify_report_signature(report, public_key_pem)
result = orchestrator.verify_client_independence(
    project_id,
    report,
    signature_verifier,
)
```

This runner is an initial Linux/systemd/Docker Compose implementation. It
does not yet support Railway-native stop/start control, Windows hosts,
Kubernetes, file-only deliveries, or source-repository acceptance. Those
delivery types need their own external adapters and acceptance tests. The
runner's SSH control and product endpoints must be configured and security
reviewed per client; no live client deployment has been tested by CI.


## Client-authorized maintenance engagement implementation

The first separate maintenance workflow is implemented in
`app/core/client_maintenance.py` and exposed through the orchestrator.
Maintenance cannot be opened until the project has a recorded client handover.
Each new engagement requires a matching project ID, named client authorizer,
traceable authorization reference, explicit scope, allowed action list,
time-limited access reference, and timezone-aware authorization/expiry times.

An engagement is separate from the original build and has its own ID and
history. Supported actions are diagnosis, patching, upgrades, deployment,
and rollback. Every recorded change must match an authorized scope item and
action. Mutating changes require test evidence, a delivery/deployment
reference, and a rollback reference. Failed tests remain blocked in history;
a later passing attempt can supersede the failed attempt, but the failed
attempt is not erased.

Closure requires every latest recorded change to be verified, a client-return
reference, and evidence that maintenance access was revoked. A client may
also revoke an active engagement early, with a revocation identity and
reference. The caller must revoke provider access first; this manager records
the evidence and closes the engagement but does not perform the provider-side
revocation. An expired engagement cannot accept new changes and must still be
closed or explicitly revoked before a new engagement can be opened. A final
product version is required at closure after any mutating change.

The orchestrator exposes:
- `open_client_maintenance_engagement(project_id, authorization)`
- `record_client_maintenance_change(project_id, engagement_id, evidence)`
- `close_client_maintenance_engagement(project_id, engagement_id, evidence)`
- `revoke_client_maintenance_engagement(project_id, engagement_id, ...)`

The maintenance record stores references to authorization and access grants,
not credentials or secret values. This is an authorization/evidence ledger;
it does not itself provision, grant, rotate, or revoke provider credentials,
connect to the client runtime, execute code changes, or deploy updates. Those
actions must be performed by a separately authorized provider adapter and
verified workflow. The original delivered product remains independent when
no maintenance engagement is active, and the project is not moved back into
the Auto Engine build pipeline merely because a maintenance record exists.


## Permanent project registry and archive

Every project receives a permanent, human-readable project code when its first
snapshot is saved. Codes use the format `AE-YYYY-NNNNNN` and are immutable for
the lifetime of the project. The existing internal `project_id` remains the
stable storage key; the project code is the Custodian-facing lookup key.
The project title is stored as the project name, initially derived from the
client's first request line when no separate title has been supplied.

The registry is an indexed SQLite catalog stored beside the existing project
records. It maintains unique project codes, project names, client names,
lifecycle status, archive status, and timestamps. Indexed lookups and bounded
searches do not need to load every project directory. Project snapshots and
event histories remain in their existing per-project storage; the registry is
an index, not a replacement for the source records or deliverable artifacts.
SQLite uses transactional sequence allocation and a unique project-code
constraint so concurrent project creation cannot intentionally allocate the
same code.

The orchestrator exposes project renaming, archive search, and read-only retrieval by project
code. The project name can be corrected later without changing the permanent code. Retrieval returns the original project snapshot, registry metadata, and
event history without opening a maintenance engagement or granting access to
the client runtime. Code-based recovery is also supported by the existing
project recovery path, so the maintenance workflow can resolve the original
project without asking the Custodian to remember an internal storage ID.

A handed-over or independence-verified project is marked archived in the
registry. Archiving is a logical catalog status: it does not move, delete, or
disconnect the project's records and does not alter the client's delivered
product. Previous project history remains available. A separate maintenance
engagement still requires a new client authorization, explicit scope, allowed
actions, and time-limited access evidence.

This is the first registry/archive foundation, not yet a complete million-
project storage deployment. The current project snapshots and event histories
are file-backed, while the registry is SQLite-backed. A production-scale
multi-host deployment will need a managed database, durable object storage for
large artifacts, backup/restore procedures, retention controls, and migration
testing at representative data volumes. The current implementation does not
claim those operational scale guarantees.


### Bulk migration of historical project records

The registry now has a bounded-memory migration path for existing project folders.
Run \`python -m scripts.migrate_project_registry\` first to produce a dry-run
report. The command does not write project codes or registry rows unless
\`--apply\` is supplied. Apply mode scans project directories incrementally,
registers records in configurable SQLite batches, and writes a missing project
code back to its original \`project.json\` through an atomic replacement.

Migration is designed to be rerun safely. Existing project codes are retained,
code collisions or malformed snapshots are reported as failures, and a bad
record does not prevent later records from being processed. Symlinked project
directories and symlinked snapshot files are skipped. The migration does not
move or delete project directories, event histories, or deliverable artifacts.
Imported codes in the \`AE-YYYY-NNNNNN\` format also advance the relevant yearly
sequence so a subsequent new project does not reuse an imported number.

The report includes scanned records, records already indexed, successful
registrations, codes backfilled, failures, and a bounded sample of error types.
The operation is a full directory scan; a million-record production migration
must still be rehearsed against a backup and measured on the actual storage
system before running against live records. This migration does not by itself
convert file-backed project snapshots or histories to a managed database or
object store.


### Immutable project version history

Every successful project save now captures a content-addressed snapshot and
registers a monotonically increasing version number for that project. The
SQLite registry stores version identity, timestamp, stage, lifecycle status,
SHA-256 checksum, snapshot location, change note, and the list of fields that
were redacted. The snapshot itself is stored under the project's private
\`versions/\` directory; it is not overwritten when later versions are saved.
Identical consecutive snapshots are deduplicated.

Version files are written with restrictive directory/file permissions where
the operating system supports them. Before a version is returned, the store
checks the project identity and SHA-256 checksum and rejects missing, tampered,
or path-escaping files. The registry supports paginated version listings and
the orchestrator can retrieve a specific historical snapshot by project code.

Likely credential fields (passwords, API keys, access/refresh tokens, secrets,
authorization values, and private keys) are replaced with a redaction marker
inside historical snapshots. Their paths are recorded in version metadata.
This prevents version history from creating additional plaintext credential
copies. A historical snapshot is therefore a record of project state with
credential values intentionally omitted, not a complete credential backup.

New saves and controlled project metadata updates create versions. The legacy
project migration also captures a baseline version for each successfully
indexed historical project. Existing event histories are preserved; old
versions that were never captured cannot be reconstructed from event entries
alone. Rerunning the migration is safe and deduplicates an unchanged baseline.

The current version-history implementation provides immutable capture,
listing, retrieval, and integrity verification. It does not yet perform
rollback/restoration of a historical snapshot. A future restore workflow must
be separately authorized, preserve/re-enter credentials safely, record the
restore as a new version rather than deleting later history, and run the
appropriate project regression and client acceptance checks.


### Approval-gated project-record recovery

Historical project versions can now be previewed and restored through
`ProjectMemory.preview_project_version_restore` and
`ProjectMemory.restore_project_version`, with matching orchestrator methods.
The Custodian identifies the project by its permanent project code, selects a
version, reviews the changed field names and redaction notes, then supplies
the exact confirmed project code, a named approver, and a traceable approval
reference before restoration is accepted.

Recovery writes the selected engineering record into the active project file
and captures that restored state as a new immutable version. It does not
overwrite or delete the selected version or any newer version. The restore
event records the source version, resulting version, approver, and approval
reference. A failed write/capture attempts to put the original project file
back through an atomic replacement.

Current project identity, lifecycle status, stage, approvals, and deployment
readiness controls are retained rather than rolled back from the historical
snapshot. Credential fields redacted in the selected snapshot are never
reintroduced as the literal redaction marker: a current value at that field
is retained, otherwise the field is omitted for safe re-entry. The project
code remains unchanged.

This is engineering-record recovery only. It does not roll back a client's
hosted application, automation, database, deployment, provider service, or
source repository; live-product rollback remains a separate deployment action
requiring its own client authorization and provider-specific evidence. The
current approval arguments are an application-level evidence gate, not a
cryptographically verified client signature or provider-side authorization.
Operational recovery should still be followed by project regression checks
and any required client acceptance review.


### Verified project archive backup and isolated recovery

The project archive now has a backup workflow in
`app/memory/project_archive_backup.py`, exposed through
`ProjectMemory` and the orchestrator. A backup includes a transactionally
copied SQLite project registry and every regular file beneath each indexed
project directory, including current project records, event histories, and
immutable version snapshots. The manifest records file sizes and SHA-256
checksums, project identities/codes, and archive format version.

Create backups only after the operator has stopped or otherwise quiesced all
project writes. The API requires an explicit `quiescence_confirmed=True`
attestation; it cannot independently stop workers or prove that no writer is
active. The backup destination must be outside the live projects directory.
SQLite is copied using SQLite's online backup API, so its WAL state is
captured consistently. Symlinks and unsupported filesystem entries inside
project folders fail the backup rather than being silently followed or
omitted.

Before restoration, the verifier checks every manifest-listed file, file
size, checksum, SQLite integrity, project folder identity, registry-to-folder
catalog agreement, and every indexed version-snapshot reference. Recovery
always writes to a new, empty destination directory. It never replaces or
overwrites the live project archive. The recovered directory can be opened
with a new `ProjectMemory(destination)` instance for validation and controlled
operational cutover.

This protects the project registry, project JSON records, event histories,
and version snapshots as one archive set. It does not yet include deliverable
exports stored outside the projects directory, external provider resources,
live client databases, external credentials, or the independent verification
keys. Those require separate backup/ownership procedures. The manifest hashes
detect accidental corruption and incomplete copies; the manifest is not
digitally signed and is not a defense against a malicious actor who can alter
both files and manifest. Store backups in a separately access-controlled,
encrypted, off-host location and retain independent copies. No live production
archive has been backed up or restored by this repository change.


### Client deliverables included in archive backup

The archive backup can now include the separately exported client deliverables
directory. The Custodian CLI uses
`AUTO_ENGINE_ARTIFACT_ROOT` (default
`artifacts/client-deliverables`) and stores its contents under
`external/client_deliverables/` inside the verified backup. Each exported
delivery version, including its artifact files and package manifest, is copied
as regular files and covered by the same size and SHA-256 checks as project
records. The source directory is optional: when it does not exist yet, the
backup records that it was unavailable rather than failing a project-only
backup. A present source containing symlinks or unsupported filesystem entries
fails closed.

The archive restore places those files under
`<restore-destination>/external/client_deliverables/`. It does not silently
write them back over the configured live artifact root. The operator must
inspect and verify the isolated restored tree before any separately approved
cutover. The restored archive therefore contains both project records/history
and the exported client deliverables needed to reconstruct the internal
delivery package, while preserving the no-overwrite recovery rule.

#### Custodian command-line workflow

Stop the Auto Engine process and any other project writers before creating a
backup. From the repository root:

```bash
python -m scripts.manage_project_archive backup --confirm-writes-paused
```

The command creates a timestamped backup beneath
`backups/project-archives` by default and includes
`artifacts/client-deliverables`. Set `AUTO_ENGINE_BACKUP_ROOT` and
`AUTO_ENGINE_ARTIFACT_ROOT` to use other storage locations. The CLI prints
the exact backup path and file counts; retain that path with the operational
backup log.

Verify a backup before attempting recovery:

```bash
python -m scripts.manage_project_archive verify --backup-path /secure/backups/project-archive-...
```

Restore to a new, empty location for inspection and validation:

```bash
python -m scripts.manage_project_archive restore --backup-path /secure/backups/project-archive-... --destination /srv/auto-engine-recovery
```

The CLI never overwrites the live project archive, the source backup, or an
existing non-empty restore destination. The `--confirm-writes-paused` flag is
an operator attestation, not an automatic process shutdown or proof that all
writers are stopped. Keep backups encrypted, access-controlled, and off-host;
the checksum manifest detects accidental changes but is not digitally signed
and cannot prevent a malicious party from replacing both data and manifest.
No live production backup or restore has been executed by this change.


## Automated Auto Engine archive protection

The repository now contains an opt-in scheduler in `app/core/archive_automation.py` for project archive and client-deliverable backups.

### Scheduled operation

- The default policy is one backup every 24 hours.
- Every scheduled backup includes the SQLite project registry, project records, event histories, immutable version snapshots, and the configured client-deliverables directory.
- A backup is immediately verified after creation. A failed verification is treated as a failed cycle.
- Default retention keeps at least the newest 14 verified backups and all verified backups younger than 90 days. Older verified backups outside those limits may be pruned.
- Unknown directories and backups that fail verification are never automatically deleted.
- A recovery drill runs after every seventh successful backup by default. It restores into an isolated temporary directory, reopens the recovered project memory, validates the project count and records, checks the restored deliverables count, then removes the temporary drill copy. The live archive and live deliverables are not modified by the drill.

### Required runtime integration and safety boundary

Scheduled backup is disabled by default. Set `AUTO_ENGINE_BACKUP_ENABLED=true` only after the actual runtime has supplied and tested two callbacks:

1. `pause_writers()` must stop new writes to both the project archive and client-deliverables directory, then wait for all in-flight writes across every worker/process to finish. It returns true only after both stores are quiescent.
2. `resume_writers()` must restore normal write operation for both stores, and must be called after every successful pause even when backup, verification, retention, or recovery testing fails.

The scheduler refuses to create a backup if the runtime does not confirm quiescence. A Python thread lock is not treated as proof that other processes or workers have stopped writing. The service is deliberately not started as a side effect of importing the orchestrator or constructing a global singleton; the application lifecycle must explicitly configure and start it after the real writer-control adapter is ready.

Environment settings:

- `AUTO_ENGINE_BACKUP_ENABLED`: false by default.
- `AUTO_ENGINE_BACKUP_ROOT`: defaults to `backups/project-archives`.
- `AUTO_ENGINE_ARTIFACT_ROOT`: defaults to `artifacts/client-deliverables`.
- `AUTO_ENGINE_BACKUP_INTERVAL_SECONDS`: defaults to 86400 (24 hours); minimum 60.
- `AUTO_ENGINE_BACKUP_RETAIN_LAST`: defaults to 14; minimum 1.
- `AUTO_ENGINE_BACKUP_RETAIN_DAYS`: defaults to 90; minimum 1.
- `AUTO_ENGINE_BACKUP_DRILL_EVERY`: defaults to 7 successful backups; minimum 1.

The scheduler exposes in-process status for its last backup, last recovery drill, counts, and last error. It does not upload backups off-host or encrypt them. Production rollout must configure separately access-controlled, encrypted, off-host backup storage and test the real pause/resume adapter. Until that runtime integration is present and exercised, the feature is an implemented, tested automation component—not an active production backup service.


### Cross-process storage writer coordination

The backup integration now has a shared storage write coordinator in
`app/core/storage_write_coordination.py`. ProjectMemory mutation entry points
and client artifact package exports acquire a shared lock before writing.
The backup lifecycle can acquire the same lock exclusively; this waits for
active cooperating writes to finish and prevents new cooperating writes until
the backup releases the lock. The lock file is shared by processes using the
same project-store path, and can be explicitly set with
`AUTO_ENGINE_STORAGE_LOCK_FILE`. The lock wait timeout is configurable with
`AUTO_ENGINE_STORAGE_LOCK_TIMEOUT_SECONDS` (default 30 seconds).

On POSIX hosts the coordinator uses advisory `flock` locks. On Windows it
uses process-safe byte-range locks and serializes writers rather than using
shared reader locks. The lock file is created with restrictive permissions
where supported. If no supported locking backend exists, coordinator
construction fails instead of silently falling back to a process-local
thread lock.

This is now the default writer-control adapter used by
`Orchestrator.configure_backup_automation()` when explicit callbacks are not
provided. The scheduler remains opt-in and must still be explicitly configured
and started by the host application's lifecycle. All processes that mutate
project records or client deliverables must use the same coordinator and lock
path; direct filesystem writes that bypass these guarded APIs are outside the
coordination guarantee. A multi-host deployment on independent local disks
must use a distributed coordination service rather than relying on a local
file lock. No production runtime has yet been configured or exercised.

This coordination makes local snapshots consistent across cooperating
Auto Engine workers. It does not encrypt backups or copy them off-host. Remote
encrypted storage, remote restore verification, secret-manager integration,
and production deployment configuration remain separate rollout work.
