"""Run client independence probes from a machine separate from Auto Engine.

The runner stops Auto Engine over SSH and intentionally does not start it again.
Keep the SSH identity and Ed25519 signing key on this independent verifier host.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
from typing import Any
from urllib.parse import quote

from app.core.independence_signatures import sign_report


class RunnerError(RuntimeError):
    """Raised when the external verifier cannot establish a safe test state."""


def _load_json(path: str) -> dict[str, Any]:
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        raise RunnerError("Unable to read verifier configuration.") from None
    if not isinstance(value, dict):
        raise RunnerError("Verifier configuration must be a JSON object.")
    return value


def _ssh(ssh: dict[str, Any], remote_command: str) -> subprocess.CompletedProcess[str]:
    command = [
        "ssh",
        "-i", str(ssh["identity_file"]),
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes",
        "-o", f"UserKnownHostsFile={ssh['known_hosts_file']}",
        "-o", "ConnectTimeout=15",
        str(ssh["host"]),
        remote_command,
    ]
    try:
        result = subprocess.run(
            command, check=False, capture_output=True, text=True, timeout=90
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RunnerError("Remote control command could not be completed.") from None
    if result.returncode != 0:
        raise RunnerError("Remote control command failed; no independence report was issued.")
    return result


def _http(
    method: str,
    url: str,
    *,
    body: dict[str, Any] | None = None,
    token: str | None = None,
    timeout: int = 20,
) -> tuple[int, Any]:
    parsed_url = urlparse(url)
    if parsed_url.scheme != "https" or not parsed_url.hostname or parsed_url.username or parsed_url.password:
        raise RunnerError("Client probe endpoints must use HTTPS without embedded credentials.")
    headers = {"Accept": "application/json"}
    data = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(1024 * 1024)
            try:
                parsed = json.loads(raw.decode("utf-8")) if raw else None
            except (UnicodeDecodeError, json.JSONDecodeError):
                parsed = None
            return response.status, parsed
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except (urllib.error.URLError, TimeoutError, OSError):
        return 0, None


def _expected_request(spec: dict[str, Any], token: str | None) -> bool:
    status, _ = _http(
        spec.get("method", "GET"),
        spec["url"],
        body=spec.get("json_body"),
        token=token,
    )
    expected = spec.get("expected_status", 200)
    return status == expected


def _record(checks: list[dict[str, Any]], name: str, passed: bool) -> None:
    checks.append({
        "name": name,
        "passed": bool(passed),
        "details": "Probe completed." if passed else "Probe failed or returned an unexpected result.",
    })


def run_independence_verification(config: dict[str, Any]) -> dict[str, Any]:
    """Stop Auto Engine, probe client runtime, and return a signed report."""
    required = ("project_id", "project_code", "handover_reference", "runtime_id", "ssh", "runtime")
    if any(not config.get(key) for key in required):
        raise RunnerError("Verifier configuration is missing required fields.")
    delivery_mode = config.get("delivery_mode", "hosted_application")
    if delivery_mode not in {"hosted_application", "automation"}:
        raise RunnerError(
            "This runner currently supports hosted applications and automations only."
        )
    ssh = config["ssh"]
    runtime = config["runtime"]
    auto_ssh = ssh.get("auto_engine", {})
    client_ssh = ssh.get("client_runtime", {})
    for target, keys in (
        (auto_ssh, ("host", "identity_file", "known_hosts_file", "service")),
        (client_ssh, ("host", "identity_file", "known_hosts_file", "compose_file", "service")),
    ):
        if not isinstance(target, dict) or any(not target.get(key) for key in keys):
            raise RunnerError("Separate Auto Engine and client-runtime SSH access is required.")
    for key in ("health_url", "operation", "persistence"):
        if not runtime.get(key):
            raise RunnerError("Client runtime probe configuration is incomplete.")

    # First stop Auto Engine remotely. If we cannot positively confirm the
    # service is inactive, do not issue any attestation at all.
    engine_service = shlex.quote(str(auto_ssh["service"]))
    _ssh(auto_ssh, f"sudo -n systemctl stop {engine_service}")
    _ssh(
        auto_ssh,
        f"if systemctl is-active --quiet {engine_service}; then exit 1; else exit 0; fi",
    )

    checks: list[dict[str, Any]] = []
    token_env = runtime.get("token_env")
    token = os.environ.get(token_env) if token_env else None
    health_status, _ = _http("GET", runtime["health_url"], token=token)
    _record(checks, "runtime_health", health_status == runtime.get("health_expected_status", 200))

    operation = runtime["operation"]
    operation_passed = _expected_request(operation, token)
    _record(checks, "client_operation", operation_passed)

    persistence = runtime["persistence"]
    nonce = secrets.token_urlsafe(24)
    write_body = persistence.get("write_json_body", {})
    if not isinstance(write_body, dict):
        raise RunnerError("Persistence write body must be a JSON object.")
    write_body = dict(write_body)
    write_body[str(persistence.get("nonce_field", "verification_nonce"))] = nonce
    write_status, write_result = _http(
        persistence.get("write_method", "POST"),
        persistence["write_url"],
        body=write_body,
        token=token,
    )
    record_id = None
    if write_status == persistence.get("write_expected_status", 201) and isinstance(write_result, dict):
        record_id = write_result.get(persistence.get("record_id_field", "id"))

    persistence_passed = False
    if record_id is not None:
        compose_file = shlex.quote(str(client_ssh["compose_file"]))
        client_service = shlex.quote(str(client_ssh["service"]))
        _ssh(client_ssh, f"docker compose -f {compose_file} restart {client_service}")
        read_template = str(persistence["read_url_template"])
        read_url = read_template.format(
            record_id=quote(str(record_id), safe=""),
            nonce=quote(nonce, safe=""),
        )
        expected_read_status = persistence.get("read_expected_status", 200)
        attempts = max(1, min(int(persistence.get("restart_read_attempts", 15)), 60))
        interval = max(0.1, min(float(persistence.get("restart_read_interval_seconds", 2)), 10))
        for attempt in range(attempts):
            read_status, read_result = _http(
                persistence.get("read_method", "GET"),
                read_url,
                token=token,
            )
            persistence_passed = (
                read_status == expected_read_status
                and isinstance(read_result, dict)
                and read_result.get(persistence.get("nonce_field", "verification_nonce")) == nonce
            )
            if persistence_passed:
                break
            if attempt + 1 < attempts:
                time.sleep(interval)
    _record(checks, "persistence_after_restart", persistence_passed)

    delivery_mode = config.get("delivery_mode", "hosted_application")
    if delivery_mode in {"hosted_application", "automation"}:
        scheduled = runtime.get("scheduled_work")
        scheduled_passed = bool(scheduled) and _expected_request(scheduled, token)
        _record(checks, "scheduled_work", scheduled_passed)

        integrations = runtime.get("essential_integrations", [])
        integration_passed = (
            isinstance(integrations, list)
            and len(integrations) > 0
            and all(isinstance(item, dict) and _expected_request(item, token) for item in integrations)
        )
        _record(checks, "essential_integrations", integration_passed)

    report = {
        "schema_version": "1.0",
        "project_id": str(config["project_id"]),
        "project_code": str(config["project_code"]),
        "handover_reference": str(config["handover_reference"]),
        "runtime_id": str(config["runtime_id"]),
        "auto_engine_state": "stopped",
        "issued_at": datetime.now(timezone.utc).isoformat(),
        "nonce": nonce,
        "checks": checks,
    }

    private_key_path = config.get("signing_private_key_file")
    if not private_key_path:
        raise RunnerError("Signing private key file is not configured.")
    try:
        key_file = Path(private_key_path).resolve()
        repository_root = Path(__file__).resolve().parents[2]
        if key_file.is_relative_to(repository_root):
            raise RunnerError("Signing private key must be stored outside the repository.")
        if key_file.stat().st_mode & 0o077:
            raise RunnerError("Signing private key permissions must be restricted to its owner.")
        private_key_pem = key_file.read_bytes()
    except RunnerError:
        raise
    except OSError:
        raise RunnerError("Unable to read external report signing key.") from None
    return sign_report(report, private_key_pem)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, help="Path to verifier JSON configuration")
    parser.add_argument("--output", required=True, help="Path for the signed report JSON")
    args = parser.parse_args(argv)
    try:
        config = _load_json(args.config)
        report = run_independence_verification(config)
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(
            json.dumps(report, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(f"Signed independence report written to {destination}")
        if not all(check["passed"] for check in report["checks"]):
            print("One or more product checks failed. Independence is NOT verified.")
            return 2
        print("All configured checks passed while Auto Engine remained stopped.")
        return 0
    except (RunnerError, KeyError, TypeError, ValueError) as exc:
        print(f"Independence verification aborted: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
