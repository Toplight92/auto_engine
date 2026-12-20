"""Generate safe operator controls for a client-owned Docker Compose runtime."""

from __future__ import annotations


def apply_client_runtime_lifecycle(files: dict[str, str]) -> None:
    """Add start, stop, restart, inspect and non-destructive retirement controls."""
    files["manage_client_runtime.py"] = r'''"""Operate the client-owned runtime without depending on Auto Engine."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time
import urllib.error
import urllib.request


def _load_identity(root):
    manifest_path = root / "manifest.json"
    if manifest_path.is_symlink() or not manifest_path.is_file():
        raise SystemExit("A regular client runtime manifest is required.")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise SystemExit("Client runtime manifest is not valid JSON.") from None
    project_id = manifest.get("project_id")
    project_code = manifest.get("project_code")
    if not isinstance(project_id, str) or not project_id.strip():
        raise SystemExit("Client runtime project identity is invalid.")
    if not isinstance(project_code, str) or not re.fullmatch(r"AE-[0-9]{4}-[0-9]{6}", project_code):
        raise SystemExit("Client runtime permanent project code is invalid.")
    if manifest.get("auto_engine_runtime_dependency") is not False:
        raise SystemExit("Refusing to operate a runtime that is not declared independent.")
    required = manifest.get("required_services")
    if not isinstance(required, list) or not required or any(not isinstance(x, str) or not x for x in required):
        raise SystemExit("Client runtime required service list is invalid.")
    return manifest, project_id, project_code, sorted(set(required))


def _run(command, root):
    try:
        result = subprocess.run(
            command, cwd=root, capture_output=True, text=True, timeout=180
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit("Docker Compose operation failed: " + type(exc).__name__) from None
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "Docker Compose returned a failure.")[:500]
        raise SystemExit(detail)
    return result.stdout.strip()


def _health():
    try:
        with urllib.request.urlopen("http://127.0.0.1:8080/health", timeout=3) as response:
            body = json.loads(response.read().decode("utf-8"))
            return response.status == 200 and body.get("status") == "healthy"
    except (OSError, urllib.error.URLError, TimeoutError, UnicodeError, json.JSONDecodeError):
        return False


def _wait_for_health(timeout_seconds=60):
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if _health():
            return True
        time.sleep(2)
    return False


def main():
    parser = argparse.ArgumentParser(
        description="Start, stop, inspect, restart or retire this client-owned runtime."
    )
    parser.add_argument("action", choices=("status", "start", "stop", "restart", "retire"))
    parser.add_argument(
        "--confirm-retire",
        action="store_true",
        help="Confirm retirement of runtime containers and networks.",
    )
    args = parser.parse_args()
    if args.action == "retire" and not args.confirm_retire:
        raise SystemExit("Retirement requires --confirm-retire.")
    if args.action != "retire" and args.confirm_retire:
        raise SystemExit("--confirm-retire is valid only with the retire action.")

    root = Path(__file__).resolve().parent
    if root.is_symlink() or not root.is_dir():
        raise SystemExit("Client runtime directory must be a real directory.")
    manifest, project_id, project_code, required = _load_identity(root)

    if args.action == "status":
        output = _run(
            ["docker", "compose", "ps", "--services", "--filter", "status=running"],
            root,
        )
        running = sorted(set(output.splitlines()))
        report = {
            "status": "RUNTIME_STATUS",
            "project_code": project_code,
            "running_services": running,
            "required_services": required,
            "all_required_services_running": set(required).issubset(running),
            "api_health": _health(),
            "checked_at": datetime.now(timezone.utc).isoformat(),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return

    if args.action == "start":
        _run(["docker", "compose", "up", "-d"], root)
        status = "RUNTIME_STARTED"
    elif args.action == "stop":
        _run(["docker", "compose", "stop"], root)
        status = "RUNTIME_STOPPED"
    elif args.action == "restart":
        _run(["docker", "compose", "restart"], root)
        status = "RUNTIME_RESTARTED"
    else:
        # docker compose down intentionally omits --volumes: client data and backups remain.
        _run(["docker", "compose", "down"], root)
        status = "RUNTIME_RETIRED"

    healthy = _wait_for_health() if args.action in ("start", "restart") else None
    if healthy is False:
        raise SystemExit("Runtime command completed but the API did not become healthy.")
    print(json.dumps({
        "status": status,
        "project_code": project_code,
        "project_id": project_id,
        "data_volumes_preserved": args.action == "retire",
        "api_health": "healthy" if healthy else None,
        "completed_at": datetime.now(timezone.utc).isoformat(),
        "message": (
            "Runtime containers and networks were removed; named client data and backup volumes were preserved."
            if args.action == "retire" else "Client runtime lifecycle operation completed."
        ),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
'''

    readme = files["README.md"]
    section = """

## Client runtime lifecycle controls

Run these commands from the client runtime package directory on the client-owned Docker host:

- python manage_client_runtime.py status — inspect running services and API health.
- python manage_client_runtime.py start — start the client runtime and wait for API health.
- python manage_client_runtime.py stop — stop client services without deleting data.
- python manage_client_runtime.py restart — restart services and wait for API health.
- python manage_client_runtime.py retire --confirm-retire — remove runtime containers and networks while preserving named client data and backup volumes.

Retirement deliberately does not pass Docker Compose's --volumes option. It does not erase the client's database or backups. Data destruction is a separate client-authorized operation and is not automated by this lifecycle command. These controls operate only the Docker Compose deployment described by this package; they do not provision or manage cloud accounts, VPS resources, DNS, TLS, or provider billing.
"""
    if "## Client runtime lifecycle controls" not in readme:
        readme += section
    files["README.md"] = readme
