"""Indexed project identity and archive registry.

The SQLite registry is a searchable index; project snapshots and event histories
remain in their existing per-project directories. Keeping these concerns separate
avoids loading or scanning every project for ordinary code-based retrieval.
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class ProjectRegistry:
    """Maintain immutable project codes and searchable project metadata."""

    def __init__(self, database_path: Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 30000")
        return connection


    @contextmanager
    def _connection(self):
        """Yield a short-lived connection and always commit/close it."""
        db = self._connect()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def _initialize(self) -> None:
        with self._connection() as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute("""
                CREATE TABLE IF NOT EXISTS project_sequences (
                    year INTEGER PRIMARY KEY,
                    next_number INTEGER NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    project_code TEXT NOT NULL UNIQUE,
                    project_name TEXT NOT NULL,
                    client_name TEXT NOT NULL DEFAULT '',
                    project_type TEXT NOT NULL DEFAULT '',
                    lifecycle_status TEXT NOT NULL DEFAULT 'active',
                    archive_status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    archived_at TEXT
                )
            """)
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_projects_name ON projects(project_name)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_projects_client ON projects(client_name)"
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_projects_archive ON projects(archive_status, updated_at)"
            )

            db.execute("""
                CREATE TABLE IF NOT EXISTS project_versions (
                    project_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    version_id TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    snapshot_path TEXT NOT NULL,
                    sha256 TEXT NOT NULL,
                    stage TEXT NOT NULL DEFAULT '',
                    lifecycle_status TEXT NOT NULL DEFAULT 'active',
                    redacted_fields_json TEXT NOT NULL DEFAULT '[]',
                    change_note TEXT NOT NULL DEFAULT '',
                    PRIMARY KEY (project_id, version_number),
                    FOREIGN KEY (project_id) REFERENCES projects(project_id)
                )
            """)
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_project_versions_created ON project_versions(project_id, created_at DESC)"
            )

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def _register_project_in_transaction(
        self,
        db: sqlite3.Connection,
        project: Dict[str, Any],
        now: str,
    ) -> str:
        project_id = str(project.get("project_id") or "").strip()
        if not project_id:
            raise ValueError("Project ID is required for registry registration.")

        created_at = str(project.get("created_at") or now)
        updated_at = str(project.get("updated_at") or now)
        project_name = (
            str(project.get("title") or project.get("name") or "").strip()
            or "Untitled project"
        )
        client_name = str(project.get("client_name") or "").strip()
        project_type = str(project.get("project_type") or "").strip()
        lifecycle_status = str(project.get("status") or "active")
        archive_status = "archived" if lifecycle_status in {
            "handed_over", "independence_verified"
        } else "active"

        existing = db.execute(
            "SELECT project_code FROM projects WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        supplied_code = str(project.get("project_code") or "").strip()

        if existing:
            code = existing["project_code"]
            if supplied_code and supplied_code != code:
                raise ValueError("Project code is immutable once assigned.")
        elif supplied_code:
            collision = db.execute(
                "SELECT project_id FROM projects WHERE project_code = ?",
                (supplied_code,),
            ).fetchone()
            if collision and collision["project_id"] != project_id:
                raise ValueError("Project code is already assigned to another project.")
            code = supplied_code
        else:
            year = datetime.now(timezone.utc).year
            sequence = db.execute(
                "SELECT next_number FROM project_sequences WHERE year = ?",
                (year,),
            ).fetchone()
            number = int(sequence["next_number"]) if sequence else 1
            code = f"AE-{year}-{number:06d}"
            db.execute(
                """
                INSERT INTO project_sequences(year, next_number)
                VALUES (?, ?)
                ON CONFLICT(year) DO UPDATE SET next_number = excluded.next_number
                """,
                (year, number + 1),
            )

        # Preserve sequence continuity when importing a previously assigned code.
        match = re.fullmatch(r"AE-(\d{4})-(\d{6})", code)
        if match:
            code_year, code_number = int(match.group(1)), int(match.group(2))
            db.execute(
                """
                INSERT INTO project_sequences(year, next_number)
                VALUES (?, ?)
                ON CONFLICT(year) DO UPDATE SET
                    next_number = MAX(project_sequences.next_number, excluded.next_number)
                """,
                (code_year, code_number + 1),
            )

        if existing:
            db.execute(
                """
                UPDATE projects SET
                    project_name = ?, client_name = ?, project_type = ?,
                    lifecycle_status = ?, archive_status = ?,
                    updated_at = ?,
                    archived_at = CASE
                        WHEN ? = 'archived' THEN COALESCE(archived_at, ?)
                        ELSE archived_at
                    END
                WHERE project_id = ?
                """,
                (
                    project_name, client_name, project_type, lifecycle_status,
                    archive_status, updated_at, archive_status, now, project_id,
                ),
            )
        else:
            db.execute(
                """
                INSERT INTO projects (
                    project_id, project_code, project_name, client_name,
                    project_type, lifecycle_status, archive_status,
                    created_at, updated_at, archived_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id, code, project_name, client_name, project_type,
                    lifecycle_status, archive_status, created_at, updated_at,
                    now if archive_status == "archived" else None,
                ),
            )
        return code


    def advance_sequences_for_codes(self, project_codes: List[str]) -> None:
        """Reserve imported code numbers before allocating any new project codes."""
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            for project_code in project_codes:
                match = re.fullmatch(r"AE-(\d{4})-(\d{6})", str(project_code).strip())
                if not match:
                    continue
                year, number = int(match.group(1)), int(match.group(2))
                db.execute(
                    """
                    INSERT INTO project_sequences(year, next_number)
                    VALUES (?, ?)
                    ON CONFLICT(year) DO UPDATE SET
                        next_number = MAX(project_sequences.next_number, excluded.next_number)
                    """,
                    (year, number + 1),
                )

    def register_project(self, project: Dict[str, Any]) -> str:
        """Register one project while preserving its permanent code."""
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return self._register_project_in_transaction(db, project, self._now())

    def register_projects(self, projects: List[Dict[str, Any]]) -> List[str]:
        """Register a bounded batch atomically to make archive migration efficient."""
        if not projects:
            return []
        now = self._now()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            return [
                self._register_project_in_transaction(db, project, now)
                for project in projects
            ]

    def get_by_code(self, project_code: str) -> Optional[Dict[str, Any]]:
        with self._connection() as db:
            row = db.execute(
                "SELECT * FROM projects WHERE project_code = ? COLLATE NOCASE",
                (project_code.strip(),),
            ).fetchone()
        return dict(row) if row else None

    def get_by_project_id(self, project_id: str) -> Optional[Dict[str, Any]]:
        with self._connection() as db:
            row = db.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        return dict(row) if row else None

    def resolve_project_id(self, reference: str) -> Optional[str]:
        value = (reference or "").strip()
        if not value:
            return None
        record = self.get_by_code(value)
        if record:
            return str(record["project_id"])
        record = self.get_by_project_id(value)
        return str(record["project_id"]) if record else None

    def search(
        self,
        query: str = "",
        *,
        client_name: Optional[str] = None,
        lifecycle_status: Optional[str] = None,
        archive_status: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Project search limit must be between 1 and 500.")
        if offset < 0:
            raise ValueError("Project search offset cannot be negative.")

        clauses: List[str] = []
        values: List[Any] = []
        if query.strip():
            pattern = f"%{query.strip()}%"
            clauses.append(
                "(project_code LIKE ? OR project_id LIKE ? OR project_name LIKE ? OR client_name LIKE ?)"
            )
            values.extend([pattern] * 4)
        if client_name:
            clauses.append("client_name LIKE ?")
            values.append(f"%{client_name.strip()}%")
        if lifecycle_status:
            clauses.append("lifecycle_status = ?")
            values.append(lifecycle_status)
        if archive_status:
            clauses.append("archive_status = ?")
            values.append(archive_status)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connection() as db:
            rows = db.execute(
                f"SELECT * FROM projects {where} ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                (*values, limit, offset),
            ).fetchall()
        return [dict(row) for row in rows]

    def mark_archived(self, project_id: str) -> Optional[Dict[str, Any]]:
        now = self._now()
        with self._connection() as db:
            cursor = db.execute("""
                UPDATE projects
                SET archive_status = 'archived',
                    archived_at = COALESCE(archived_at, ?),
                    updated_at = ?
                WHERE project_id = ?
            """, (now, now, project_id))
            if cursor.rowcount == 0:
                return None
            row = db.execute(
                "SELECT * FROM projects WHERE project_id = ?", (project_id,)
            ).fetchone()
        return dict(row)


    def record_project_version(
        self,
        *,
        project_id: str,
        snapshot_path: str,
        sha256: str,
        stage: str,
        lifecycle_status: str,
        redacted_fields: List[str],
        change_note: str,
    ) -> Dict[str, Any]:
        """Append a version record; an identical latest snapshot is deduplicated."""
        import json
        import uuid

        now = self._now()
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            latest = db.execute(
                """
                SELECT * FROM project_versions
                WHERE project_id = ?
                ORDER BY version_number DESC LIMIT 1
                """,
                (project_id,),
            ).fetchone()
            if latest and latest["sha256"] == sha256:
                record = dict(latest)
                record["created"] = False
                return record

            next_number = int(latest["version_number"]) + 1 if latest else 1
            version_id = uuid.uuid4().hex
            db.execute(
                """
                INSERT INTO project_versions (
                    project_id, version_number, version_id, created_at,
                    snapshot_path, sha256, stage, lifecycle_status,
                    redacted_fields_json, change_note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    project_id, next_number, version_id, now, snapshot_path,
                    sha256, stage, lifecycle_status,
                    json.dumps(redacted_fields, ensure_ascii=False), change_note,
                ),
            )
            row = db.execute(
                """
                SELECT * FROM project_versions
                WHERE project_id = ? AND version_number = ?
                """,
                (project_id, next_number),
            ).fetchone()
        record = dict(row)
        record["created"] = True
        return record

    @staticmethod
    def _decode_version_record(row: sqlite3.Row) -> Dict[str, Any]:
        import json

        record = dict(row)
        record["redacted_fields"] = json.loads(record.pop("redacted_fields_json"))
        return record

    def list_project_versions(
        self,
        project_id: str,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("Version list limit must be between 1 and 500.")
        if offset < 0:
            raise ValueError("Version list offset cannot be negative.")
        with self._connection() as db:
            rows = db.execute(
                """
                SELECT * FROM project_versions
                WHERE project_id = ?
                ORDER BY version_number DESC
                LIMIT ? OFFSET ?
                """,
                (project_id, limit, offset),
            ).fetchall()
        return [self._decode_version_record(row) for row in rows]

    def get_project_version(
        self,
        project_id: str,
        version_number: int,
    ) -> Optional[Dict[str, Any]]:
        if version_number < 1:
            raise ValueError("Version number must be positive.")
        with self._connection() as db:
            row = db.execute(
                """
                SELECT * FROM project_versions
                WHERE project_id = ? AND version_number = ?
                """,
                (project_id, version_number),
            ).fetchone()
        return self._decode_version_record(row) if row else None
