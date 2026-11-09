"""Command-line client for reviewing local Auto Engine upgrade approvals."""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Any, Dict, List, Optional
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


DEFAULT_API = "http://127.0.0.1:8765"


def _request(
    method: str,
    path: str,
    *,
    token: str,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    data = (
        json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if payload is not None
        else None
    )
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"

    request = Request(
        f"{DEFAULT_API}{path}",
        data=data,
        headers=headers,
        method=method,
    )
    with urlopen(request, timeout=5) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not isinstance(result, dict):
        raise ValueError("Approval API returned an invalid response.")
    return result


def _print_requests(records: List[Dict[str, Any]]) -> None:
    if not records:
        print("No approval requests found.")
        return

    for record in records:
        print(f"Request: {record.get('request_id', '')}")
        print(f"  Action: {record.get('action', '')}")
        print(f"  Target: {record.get('target', '')}")
        print(f"  Version: {record.get('version', '')}")
        print(f"  SHA-256: {record.get('artifact_digest', '')}")
        print(f"  Status: {record.get('status', '')}")
        print(f"  Expires: {record.get('expires_at', '')}")
        if record.get("decision_reason"):
            print(f"  Decision: {record['decision_reason']}")
        print()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Review and decide Auto Engine capability upgrade requests."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    list_command = commands.add_parser(
        "list",
        help="List approval requests.",
    )
    list_command.add_argument(
        "--status",
        choices=("pending", "approved", "rejected", "expired"),
        default="pending",
    )

    for decision in ("approve", "reject"):
        command = commands.add_parser(
            decision,
            help=f"{decision.capitalize()} one approval request.",
        )
        command.add_argument("request_id")
        command.add_argument(
            "--reason",
            required=True,
            help="Human-readable reason for the decision.",
        )

    register_command = commands.add_parser(
        "register",
        help="Register an already-approved generated implementation.",
    )
    register_command.add_argument("request_id")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    token = os.getenv("AUTO_ENGINE_APPROVER_TOKEN", "")
    if not token:
        print(
            "AUTO_ENGINE_APPROVER_TOKEN is not configured.",
            file=sys.stderr,
        )
        return 2

    try:
        if args.command == "list":
            result = _request(
                "GET",
                f"/approvals?status={args.status}",
                token=token,
            )
            records = result.get("requests")
            if not isinstance(records, list):
                raise ValueError("Approval API returned an invalid request list.")
            _print_requests(records)
            return 0

        if args.command == "register":
            result = _request(
                "POST",
                f"/approvals/{args.request_id}/register",
                token=token,
            )
            if result.get("registered") is not True:
                raise ValueError("Approval API did not confirm implementation registration.")
            print(
                f"Registered {result.get('tool_name', 'capability')}; "
                "per-execution approval remains required."
            )
            return 0

        decision = "approved" if args.command == "approve" else "rejected"
        result = _request(
            "POST",
            f"/approvals/{args.request_id}/decision",
            token=token,
            payload={
                "decision": decision,
                "reason": args.reason,
            },
        )
        record = result.get("request")
        if not isinstance(record, dict):
            raise ValueError("Approval API returned an invalid decision record.")
        print(
            f"Request {record.get('request_id', args.request_id)} "
            f"was {record.get('status', decision)}."
        )
        return 0
    except HTTPError as exc:
        print(
            f"Approval API rejected the request (HTTP {exc.code}).",
            file=sys.stderr,
        )
        return 1
    except (URLError, TimeoutError, OSError):
        print(
            "Could not connect to the local approval API. "
            "Start it with: python -m app.api.approval_server",
            file=sys.stderr,
        )
        return 1
    except (ValueError, json.JSONDecodeError):
        print("Approval API returned invalid data.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
