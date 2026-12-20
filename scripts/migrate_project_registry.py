"""Run a dry-run or apply the legacy project registry migration.

Usage:
    python -m scripts.migrate_project_registry
    python -m scripts.migrate_project_registry --apply
"""
from __future__ import annotations

import argparse
import json

from app.memory.project_memory import ProjectMemory


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Write registry entries and backfill missing project codes. Omit for dry-run.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=250,
        help="Maximum projects registered per SQLite transaction (1-1000).",
    )
    args = parser.parse_args()

    memory = ProjectMemory()
    result = memory.migrate_legacy_projects(
        batch_size=args.batch_size,
        dry_run=not args.apply,
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 1 if result["failed"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
