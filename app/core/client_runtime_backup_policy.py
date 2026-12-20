"""Add automated daily backups and conservative retention to generated client runtimes."""

from __future__ import annotations


def apply_client_runtime_backup_policy(files: dict[str, str]) -> None:
    """Install a client-owned backup service and safe project-scoped pruning."""
    backup = files["backup_client_runtime.py"]
    backup = backup.replace(
        '    parser.add_argument("--backup-dir", default="../client-runtime-backups")',
        '    parser.add_argument("--backup-dir", default=os.environ.get("CLIENT_BACKUP_DIR", "/backups"))',
        1,
    )
    backup = backup.replace(
        '    parser.add_argument("--backup", action="store_true")\n'
        '    parser.add_argument("--restore", metavar="BACKUP_FILE")\n'
        '    parser.add_argument("--confirm-services-stopped", action="store_true")\n'
        '    args = parser.parse_args()\n'
        '    if args.backup == bool(args.restore):\n'
        '        raise SystemExit("Choose exactly one of --backup or --restore.")\n',
        '    parser.add_argument("--backup", action="store_true")\n'
        '    parser.add_argument("--restore", metavar="BACKUP_FILE")\n'
        '    parser.add_argument("--prune", action="store_true")\n'
        '    parser.add_argument("--keep-last", type=int, default=int(os.environ.get("CLIENT_BACKUP_KEEP_LAST", "14")))\n'
        '    parser.add_argument("--retention-days", type=int, default=int(os.environ.get("CLIENT_BACKUP_RETENTION_DAYS", "30")))\n'
        '    parser.add_argument("--confirm-services-stopped", action="store_true")\n'
        '    args = parser.parse_args()\n'
        '    if sum(bool(value) for value in (args.backup, args.restore, args.prune)) != 1:\n'
        '        raise SystemExit("Choose exactly one of --backup, --restore or --prune.")\n',
        1,
    )
    prune_code = '''

def prune_backups(backup_dir, project_id, project_code, keep_last=14, retention_days=30):
    """Delete only verified, same-project routine backups outside retention policy."""
    if isinstance(keep_last, bool) or not isinstance(keep_last, int) or not 1 <= keep_last <= 365:
        raise SystemExit("--keep-last must be between 1 and 365.")
    if isinstance(retention_days, bool) or not isinstance(retention_days, int) or not 1 <= retention_days <= 3650:
        raise SystemExit("--retention-days must be between 1 and 3650.")
    folder = Path(backup_dir).expanduser()
    if folder.is_symlink():
        raise SystemExit("Backup directory cannot be a symbolic link.")
    if not folder.exists():
        return []
    if not folder.is_dir():
        raise SystemExit("Backup path must be a directory.")
    folder = folder.resolve()
    candidates = []
    for database in folder.glob(project_code + "-*.sqlite3"):
        if database.is_symlink() or not database.is_file():
            continue
        metadata_path = database.with_suffix(database.suffix + ".json")
        if metadata_path.is_symlink() or not metadata_path.is_file():
            continue
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if (
                metadata.get("schema_version") != "1.0"
                or metadata.get("project_id") != project_id
                or metadata.get("project_code") != project_code
                or metadata.get("database_file") != database.name
                or metadata.get("purpose") != "scheduled_or_manual"
                or metadata.get("integrity_check") != "ok"
                or metadata.get("sha256") != _sha256(database)
                or not _integrity(database)
            ):
                continue
            created = datetime.fromisoformat(metadata["created_at"].replace("Z", "+00:00"))
            candidates.append((created.timestamp(), database, metadata_path))
        except (OSError, UnicodeError, ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
    candidates.sort(key=lambda item: item[0], reverse=True)
    cutoff = datetime.now(timezone.utc).timestamp() - retention_days * 86400
    removed = []
    for index, (created_at, database, metadata_path) in enumerate(candidates):
        if index < keep_last and created_at >= cutoff:
            continue
        database.unlink()
        metadata_path.unlink()
        removed.append(database.name)
    return removed
'''
    if "def prune_backups(" not in backup:
        anchor = "\ndef main():\n"
        if anchor not in backup:
            raise ValueError("Backup utility main insertion point was not found.")
        backup = backup.replace(anchor, prune_code + anchor, 1)
    backup = backup.replace(
        '    if args.backup:\n'
        '        database, metadata = create_backup(\n'
        '            args.database, args.backup_dir, project_id, project_code\n'
        '        )\n',
        '    if args.prune:\n'
        '        removed = prune_backups(args.backup_dir, project_id, project_code, args.keep_last, args.retention_days)\n'
        '        print(json.dumps({"status": "BACKUP_RETENTION_APPLIED", "project_code": project_code, "deleted_count": len(removed), "deleted_files": removed}, indent=2))\n'
        '        return\n'
        '    if args.backup:\n'
        '        database, metadata = create_backup(\n'
        '            args.database, args.backup_dir, project_id, project_code\n'
        '        )\n',
        1,
    )
    required = ("def prune_backups(", "--prune", "BACKUP_RETENTION_APPLIED", '"/backups"')
    if any(token not in backup for token in required):
        raise ValueError("Generated backup retention instrumentation was not applied completely.")
    files["backup_client_runtime.py"] = backup

    files["backup_scheduler.py"] = r'''"""Run daily verified backups and bounded retention inside the client deployment."""
import os
import subprocess
import sys
import time

BACKUP_SCRIPT = os.path.join(os.path.dirname(__file__), "backup_client_runtime.py")


def _bounded_env(name, default, minimum, maximum):
    try:
        value = int(os.environ.get(name, str(default)))
    except (TypeError, ValueError):
        value = default
    return max(minimum, min(maximum, value))


def main():
    interval = _bounded_env("CLIENT_BACKUP_INTERVAL_SECONDS", 86400, 3600, 604800)
    keep_last = _bounded_env("CLIENT_BACKUP_KEEP_LAST", 14, 1, 365)
    retention_days = _bounded_env("CLIENT_BACKUP_RETENTION_DAYS", 30, 1, 3650)
    while True:
        commands = [
            [sys.executable, BACKUP_SCRIPT, "--backup", "--backup-dir", os.environ.get("CLIENT_BACKUP_DIR", "/backups")],
            [sys.executable, BACKUP_SCRIPT, "--prune", "--backup-dir", os.environ.get("CLIENT_BACKUP_DIR", "/backups"),
             "--keep-last", str(keep_last), "--retention-days", str(retention_days)],
        ]
        for command in commands:
            try:
                subprocess.run(command, check=True, timeout=3600)
            except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                print("Client backup operation failed: " + type(exc).__name__, file=sys.stderr, flush=True)
                break
        time.sleep(interval)


if __name__ == "__main__":
    main()
'''

    compose = files["docker-compose.yml"]
    backup_service = '''  backup:
    build: .
    command: ["python","backup_scheduler.py"]
    env_file: .env
    volumes: [client_data:/data, backup_data:/backups]
    depends_on:
      api:
        condition: service_healthy
    restart: unless-stopped
'''
    if "\n  backup:\n" not in compose:
        anchor = "\nvolumes:\n"
        if anchor not in compose:
            raise ValueError("Docker Compose volume insertion point was not found.")
        compose = compose.replace(anchor, "\n" + backup_service + anchor, 1)
    files["docker-compose.yml"] = compose

    env_example = files[".env.example"]
    if "CLIENT_BACKUP_INTERVAL_SECONDS=" not in env_example:
        env_example += (
            "CLIENT_BACKUP_INTERVAL_SECONDS=86400\n"
            "CLIENT_BACKUP_KEEP_LAST=14\n"
            "CLIENT_BACKUP_RETENTION_DAYS=30\n"
            "CLIENT_BACKUP_DIR=/backups\n"
        )
    files[".env.example"] = env_example

    readme = files["README.md"]
    old_backup_intro = "Database backup: run docker compose exec api python backup_client_runtime.py --backup"
    if old_backup_intro in readme:
        readme = readme.replace(
            old_backup_intro,
            "Automated database backups: the client-owned backup service creates a verified SQLite online backup every 24 hours and prunes old routine backups. Defaults retain the newest 14 backups and backups no older than 30 days; configure CLIENT_BACKUP_INTERVAL_SECONDS, CLIENT_BACKUP_KEEP_LAST, and CLIENT_BACKUP_RETENTION_DAYS in .env. The backup service and API share the persistent backup_data volume mounted at /backups. A failed backup is logged and retried on the next cycle. Manual backup remains available with docker compose exec api python backup_client_runtime.py --backup."
        )
    files["README.md"] = readme
