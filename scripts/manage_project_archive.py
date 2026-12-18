"""Custodian CLI for project archive backup, verification, and isolated restore.

Examples:
  python -m scripts.manage_project_archive backup --confirm-writes-paused
  python -m scripts.manage_project_archive verify --backup-path /secure/backups/project-archive-...
  python -m scripts.manage_project_archive restore --backup-path /secure/backups/project-archive-... --destination /srv/auto-engine-recovery
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any

from app.core.config import BASE_DIR, PROJECTS_DIR
from app.memory.project_memory import ProjectMemory


def _configured_path(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (BASE_DIR / path).resolve()


def _default_backup_root() -> Path:
    return _configured_path(
        os.environ.get("AUTO_ENGINE_BACKUP_ROOT", "backups/project-archives")
    )


def _default_deliverables_root() -> Path:
    return _configured_path(
        os.environ.get("AUTO_ENGINE_ARTIFACT_ROOT", "artifacts/client-deliverables")
    )


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Back up and recover Auto Engine project records and client deliverables."
    )
    parser.add_argument(
        "--projects-dir",
        default=str(PROJECTS_DIR),
        help="Project archive directory (default: configured PROJECTS_DIR).",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    backup = commands.add_parser("backup", help="Create a verified archive backup.")
    backup.add_argument("--backup-root", default=str(_default_backup_root()))
    backup.add_argument("--deliverables-dir", default=str(_default_deliverables_root()))
    backup.add_argument(
        "--confirm-writes-paused",
        action="store_true",
        help="Required attestation: stop project writers before starting the backup.",
    )

    verify = commands.add_parser("verify", help="Verify a backup without modifying it.")
    verify.add_argument("--backup-path", required=True)

    restore = commands.add_parser(
        "restore",
        help="Restore a verified archive into a new, separate directory.",
    )
    restore.add_argument("--backup-path", required=True)
    restore.add_argument("--destination", required=True)
    return parser


def run(args: argparse.Namespace) -> dict[str, Any]:
    memory = ProjectMemory(Path(args.projects_dir))
    if args.command == "backup":
        if not args.confirm_writes_paused:
            raise ValueError(
                "Backup blocked. Stop project writers, then pass --confirm-writes-paused."
            )
        result = memory.create_project_archive_backup(
            Path(args.backup_root),
            quiescence_confirmed=True,
            additional_sources={
                "client_deliverables": Path(args.deliverables_dir),
            },
        )
        result["deliverables_source"] = str(Path(args.deliverables_dir).expanduser().resolve())
        result["backup_root"] = str(Path(args.backup_root).expanduser().resolve())
        return result

    if args.command == "verify":
        return memory.verify_project_archive_backup(Path(args.backup_path))

    if args.command == "restore":
        return memory.restore_project_archive_backup(
            Path(args.backup_path),
            Path(args.destination),
        )

    raise ValueError(f"Unsupported command: {args.command}")


def main() -> int:
    parser = _build_parser()
    args = parser.parse_args()
    try:
        result = run(args)
    except Exception as exc:
        parser.exit(2, f"ERROR: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
