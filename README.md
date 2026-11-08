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
