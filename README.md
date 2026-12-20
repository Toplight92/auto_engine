# Auto Engine — AI Automation Engineer

Auto Engine is a local-first, provider-neutral AI Automation Engineer designed to understand real-world automation requests, analyse requirements, plan solutions, coordinate specialised agents, and execute tasks through verified capabilities.

## Core direction

- Understand natural-language client requests.
- Classify tasks and gather missing requirements.
- Design architectures and automation workflows.
- Coordinate specialised engineering agents.
- Use registered tools and verified integrations.
- Maintain project state, history, and foundational knowledge.
- Require human approval where appropriate.
- Never claim an action or capability succeeded unless it has been verified.

## Independent client delivery

Auto Engine follows a builder-and-handover model: it builds a client-specific deliverable, verifies it, packages or deploys it independently, hands it over, and returns to engineering. The client product must not depend on Auto Engine staying online. Maintenance is a separate, authorized engagement. See [the independent client product delivery contract](docs/independent-client-product-delivery.md) for the lifecycle, ownership rules, delivery states, and implementation gates.

## AI architecture

The primary development direction uses a locally hosted Qwen model through llama.cpp. The system is designed to remain provider-neutral rather than depending on a single AI vendor.

## Safety and execution boundaries

Planning a capability does not mean that capability is executable. External platforms require implemented and verified integrations before the system can claim to operate them.

Production deployment remains gated. Human approval and execution safeguards must not be bypassed.

## Project structure

- `app/` — application logic, agents, tools, memory, and orchestration.
- `tests/` — automated tests.
- `knowledge/` — foundational knowledge.
- `projects/` — runtime project records; client data is excluded from source control.
- `logs/` — runtime logs; excluded from source control.
- `requirements.txt` — runtime Python dependencies.
- `requirements-dev.txt` — development and testing dependencies.

## Development

Install runtime dependencies:

    python -m pip install -r requirements.txt

Install development dependencies:

    python -m pip install -r requirements-dev.txt

Run tests:

    python -m pytest -q

## Backup policy

Source code is maintained separately from runtime client records and historical recovery copies. Sensitive project data must be backed up separately and securely.


## Local upgrade approval service

The optional local approval API runs on loopback only:

    python -m app.api.approval_server

Before starting it, configure `AUTO_ENGINE_APPROVER_TOKEN` and `AUTO_ENGINE_APPROVER_ID` through the environment or deployment secret manager. Never commit the token. The API listens on `127.0.0.1:8765`; it is not intended for direct remote exposure. In another local terminal, use `python -m app.api.approval_cli list` to review requests, then `python -m app.api.approval_cli approve <request_id> --reason "..."` or `reject` to record a decision. See [the safe-upgrade security notes](docs/SAFE_UPGRADE_SECURITY.md) for the approval, artifact, and execution boundaries.

## Live capability research

Auto Engine can search the public web for documentation and fetch candidate
pages before capability design. Search snippets are never treated as evidence.
Fetched pages are accepted only from explicitly configured HTTPS documentation
hosts; redirects are revalidated, private-network destinations are blocked,
and response sizes and timeouts are bounded.

Configure an exact, comma-separated allowlist of official documentation hosts
in the runtime environment (never in source control), for example:

    AUTO_ENGINE_RESEARCH_TRUSTED_DOMAINS=developers.example.com,api.example.com

The example domains above are placeholders. Replace them with the official
documentation hosts for services Auto Engine is permitted to research. Do not
use wildcard entries. With no allowlist, live research is disabled and the
research result remains incomplete; generic candidate descriptions are only
discovery hints, not proof that an API or integration exists.

Retrieved documentation is hashed and supplied to the design model as
untrusted reference material. The model cannot create verification evidence,
invent verified API domains, or approve access. Independent security and
integration verification, capability-contract validation, isolated testing,
and human approval remain separate gates. Live research does not grant account
access, store credentials, execute generated code, or enable new capabilities.
