"""Durable, integrity-checked storage for capability upgrade artifacts.

Snapshots are immutable and content-verified. Rollback preparation only creates
an isolated staging copy and a pending request; it never replaces or activates
a live implementation.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from typing import Any, Dict, List, Optional
import uuid


@dataclass(frozen=True)
class ArtifactSnapshot:
    """Immutable metadata for one stored artifact version."""

    capability: str
    version: str
    digest: str
    path: str
    file_count: int
    total_bytes: int
    created_at: str


@dataclass(frozen=True)
class RollbackPreparation:
    """A verified rollback copy awaiting explicit human approval."""

    request_id: str
    capability: str
    version: str
    digest: str
    staging_path: str
    status: str
    created_at: str


class ArtifactStore:
    """Persist immutable artifact snapshots and prepare safe rollback copies."""

    name = "artifact_store"
    MAX_FILES = 500
    MAX_TOTAL_BYTES = 10_000_000
    MAX_FILE_BYTES = 1_000_000
    SCHEMA_VERSION = 1
    COMPONENT_PATTERN = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        if base_dir is None:
            base_dir = Path(__file__).resolve().parents[2] / "runtime" / "upgrade_artifacts"
        self.base_dir = Path(base_dir).expanduser()
        if self.base_dir.is_symlink():
            raise ValueError("Artifact store root must not be a symbolic link.")
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.base_dir = self.base_dir.resolve(strict=True)

    @classmethod
    def _component(cls, value: str, label: str) -> str:
        normalized = str(value).strip().lower()
        if (
            not normalized
            or normalized in {".", ".."}
            or not cls.COMPONENT_PATTERN.fullmatch(normalized)
        ):
            raise ValueError(f"Invalid {label}.")
        return normalized

    def _assert_no_symlink_components(self, path: Path) -> None:
        """Reject paths that escape the store or traverse symbolic links."""
        try:
            relative = Path(path).relative_to(self.base_dir)
        except ValueError as exc:
            raise ValueError("Artifact store path escapes its configured root.") from exc

        current = self.base_dir
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise ValueError("Artifact store paths must not traverse symbolic links.")

    def _ensure_directory(self, path: Path) -> None:
        self._assert_no_symlink_components(path)
        path.mkdir(parents=True, exist_ok=True)
        self._assert_no_symlink_components(path)
        if not path.is_dir():
            raise ValueError("Artifact store path is not a directory.")

    def _capability_dir(self, capability: str) -> Path:
        safe_capability = self._component(capability, "capability")
        return self.base_dir / "snapshots" / safe_capability

    def _snapshot_dir(self, capability: str, version: str) -> Path:
        safe_version = self._component(version, "version")
        return self._capability_dir(capability) / safe_version

    @staticmethod
    def _canonical_json(value: Any) -> bytes:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    @classmethod
    def _manifest_digest(cls, files: List[Dict[str, Any]]) -> str:
        return hashlib.sha256(cls._canonical_json(files)).hexdigest()

    @staticmethod
    def _safe_relative_path(value: str) -> str:
        path = PurePosixPath(value)
        if (
            not value
            or path.is_absolute()
            or any(part in {"", ".", ".."} for part in path.parts)
            or "\\" in value
        ):
            raise ValueError("Artifact manifest contains an unsafe path.")
        return path.as_posix()

    def snapshot(
        self,
        capability: str,
        version: str,
        source_dir: Path,
    ) -> ArtifactSnapshot:
        """Copy a directory into an immutable, content-addressed version record."""

        target = self._snapshot_dir(capability, version)
        source = Path(source_dir).expanduser()
        if source.is_symlink():
            raise ValueError("Artifact source directory must not be a symbolic link.")
        source = source.resolve(strict=True)
        if not source.is_dir():
            raise ValueError("Artifact source must be an existing directory.")

        if source == self.base_dir or self.base_dir in source.parents or source in self.base_dir.parents:
            raise ValueError("Artifact source and store directories must be separate.")

        self._ensure_directory(target.parent)
        self._assert_no_symlink_components(target)
        staging = Path(tempfile.mkdtemp(prefix=".snapshot-", dir=target.parent))
        entries: List[Dict[str, Any]] = []
        total_bytes = 0

        try:
            for current, dirs, filenames in os.walk(source, topdown=True, followlinks=False):
                current_path = Path(current)
                dirs.sort()
                filenames.sort()

                for directory in list(dirs):
                    directory_path = current_path / directory
                    if directory_path.is_symlink():
                        raise ValueError("Artifact contains a symbolic-link directory.")

                for filename in filenames:
                    source_file = current_path / filename
                    if source_file.is_symlink():
                        raise ValueError("Artifact contains a symbolic-link file.")
                    if not source_file.is_file():
                        raise ValueError("Artifact contains a non-regular file.")

                    relative = source_file.relative_to(source).as_posix()
                    relative = self._safe_relative_path(relative)
                    if len(entries) >= self.MAX_FILES:
                        raise ValueError("Artifact exceeds the maximum file count.")

                    size = source_file.stat().st_size
                    if size > self.MAX_FILE_BYTES:
                        raise ValueError("Artifact contains a file larger than the allowed limit.")
                    total_bytes += size
                    if total_bytes > self.MAX_TOTAL_BYTES:
                        raise ValueError("Artifact exceeds the maximum total size.")

                    destination = staging.joinpath(*PurePosixPath(relative).parts)
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    digest = hashlib.sha256()
                    copied = 0
                    with source_file.open("rb") as reader, destination.open("xb") as writer:
                        while True:
                            chunk = reader.read(64 * 1024)
                            if not chunk:
                                break
                            copied += len(chunk)
                            if copied > self.MAX_FILE_BYTES:
                                raise ValueError("Artifact file changed beyond the allowed size.")
                            digest.update(chunk)
                            writer.write(chunk)
                    if copied != size:
                        raise ValueError("Artifact changed while it was being snapshotted.")
                    # The sandbox runs as an unprivileged UID; snapshots
                    # must be readable there while remaining mounted read-only.
                    os.chmod(destination, 0o644)
                    entries.append({
                        "path": relative,
                        "size": copied,
                        "sha256": digest.hexdigest(),
                    })

            entries.sort(key=lambda item: item["path"])
            artifact_digest = self._manifest_digest(entries)
            created_at = datetime.now(timezone.utc).isoformat()
            manifest = {
                "schema_version": self.SCHEMA_VERSION,
                "capability": self._component(capability, "capability"),
                "version": self._component(version, "version"),
                "digest": artifact_digest,
                "file_count": len(entries),
                "total_bytes": total_bytes,
                "created_at": created_at,
                "files": entries,
            }
            manifest_path = staging / "manifest.json"
            with manifest_path.open("x", encoding="utf-8") as handle:
                json.dump(manifest, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(manifest_path, 0o644)
            for current, dirs, _filenames in os.walk(staging, topdown=False):
                for directory in dirs:
                    os.chmod(Path(current) / directory, 0o755)
                os.chmod(Path(current), 0o755)

            if target.exists():
                existing = self.verify_snapshot(capability, version)
                if existing.digest != artifact_digest:
                    raise FileExistsError(
                        "This capability version already exists with different content."
                    )
                return existing

            os.replace(staging, target)
            return ArtifactSnapshot(
                capability=manifest["capability"],
                version=manifest["version"],
                digest=artifact_digest,
                path=str(target),
                file_count=len(entries),
                total_bytes=total_bytes,
                created_at=created_at,
            )
        finally:
            if staging.exists():
                shutil.rmtree(staging, ignore_errors=True)

    def verify_snapshot(self, capability: str, version: str) -> ArtifactSnapshot:
        """Verify the manifest and every stored file before returning a snapshot."""

        snapshot_dir = self._snapshot_dir(capability, version)
        self._assert_no_symlink_components(snapshot_dir)
        if not snapshot_dir.is_dir():
            raise FileNotFoundError("Artifact snapshot does not exist.")

        manifest_path = snapshot_dir / "manifest.json"
        if manifest_path.is_symlink() or not manifest_path.is_file():
            raise ValueError("Artifact snapshot manifest is missing or unsafe.")

        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError("Artifact snapshot manifest is invalid.") from exc

        if not isinstance(manifest, dict) or manifest.get("schema_version") != self.SCHEMA_VERSION:
            raise ValueError("Unsupported artifact snapshot manifest.")

        safe_capability = self._component(capability, "capability")
        safe_version = self._component(version, "version")
        if manifest.get("capability") != safe_capability or manifest.get("version") != safe_version:
            raise ValueError("Artifact snapshot identity does not match its location.")

        entries = manifest.get("files")
        if not isinstance(entries, list) or len(entries) > self.MAX_FILES:
            raise ValueError("Artifact snapshot file list is invalid.")

        seen = set()
        total_bytes = 0
        for entry in entries:
            if not isinstance(entry, dict):
                raise ValueError("Artifact snapshot contains an invalid file entry.")
            relative = self._safe_relative_path(str(entry.get("path", "")))
            if relative in seen:
                raise ValueError("Artifact snapshot contains duplicate file paths.")
            seen.add(relative)

            expected_size = entry.get("size")
            expected_hash = entry.get("sha256")
            if not isinstance(expected_size, int) or expected_size < 0:
                raise ValueError("Artifact snapshot contains an invalid file size.")
            if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
                raise ValueError("Artifact snapshot contains an invalid file digest.")

            file_path = snapshot_dir.joinpath(*PurePosixPath(relative).parts)
            if file_path.is_symlink() or not file_path.is_file():
                raise ValueError("Artifact snapshot file is missing or unsafe.")
            digest = hashlib.sha256()
            actual_size = 0
            with file_path.open("rb") as handle:
                for chunk in iter(lambda: handle.read(64 * 1024), b""):
                    actual_size += len(chunk)
                    digest.update(chunk)
            if actual_size != expected_size or digest.hexdigest() != expected_hash:
                raise ValueError("Artifact snapshot integrity verification failed.")
            total_bytes += actual_size
            if actual_size > self.MAX_FILE_BYTES or total_bytes > self.MAX_TOTAL_BYTES:
                raise ValueError("Artifact snapshot exceeds configured size limits.")

        if self._manifest_digest(entries) != manifest.get("digest"):
            raise ValueError("Artifact snapshot manifest digest is invalid.")
        if manifest.get("file_count") != len(entries) or manifest.get("total_bytes") != total_bytes:
            raise ValueError("Artifact snapshot manifest totals are inconsistent.")

        actual_files = set()
        for current, dirs, filenames in os.walk(snapshot_dir, followlinks=False):
            for directory in dirs:
                if (Path(current) / directory).is_symlink():
                    raise ValueError("Artifact snapshot contains a symbolic-link directory.")
            for filename in filenames:
                path = Path(current) / filename
                if path != manifest_path:
                    actual_files.add(path.relative_to(snapshot_dir).as_posix())
        if actual_files != seen:
            raise ValueError("Artifact snapshot contains missing or unexpected files.")

        return ArtifactSnapshot(
            capability=safe_capability,
            version=safe_version,
            digest=manifest["digest"],
            path=str(snapshot_dir),
            file_count=len(entries),
            total_bytes=total_bytes,
            created_at=str(manifest.get("created_at", "")),
        )

    def list_snapshots(self, capability: str) -> List[ArtifactSnapshot]:
        """List valid snapshots for one capability in version-name order."""

        capability_dir = self._capability_dir(capability)
        self._assert_no_symlink_components(capability_dir)
        if not capability_dir.exists():
            return []
        if not capability_dir.is_dir():
            raise ValueError("Capability snapshot directory is unsafe.")

        snapshots = []
        for item in sorted(capability_dir.iterdir(), key=lambda path: path.name):
            if item.name.startswith(".") or item.is_symlink() or not item.is_dir():
                continue
            snapshots.append(self.verify_snapshot(capability, item.name))
        return snapshots

    def _verify_staged_copy(self, snapshot_dir: Path, staging_dir: Path) -> None:
        """Verify that a rollback staging copy exactly matches its snapshot."""
        manifest = json.loads(
            (snapshot_dir / "manifest.json").read_text(encoding="utf-8")
        )
        expected = {
            entry["path"]: (entry["size"], entry["sha256"])
            for entry in manifest["files"]
        }
        actual = set()

        for current, dirs, filenames in os.walk(
            staging_dir,
            topdown=True,
            followlinks=False,
        ):
            current_path = Path(current)
            for directory in dirs:
                if (current_path / directory).is_symlink():
                    raise ValueError("Rollback staging contains a symbolic-link directory.")
            for filename in filenames:
                file_path = current_path / filename
                if file_path.is_symlink() or not file_path.is_file():
                    raise ValueError("Rollback staging contains an unsafe file.")
                relative = file_path.relative_to(staging_dir).as_posix()
                actual.add(relative)
                digest = hashlib.sha256()
                size = 0
                with file_path.open("rb") as handle:
                    for chunk in iter(lambda: handle.read(64 * 1024), b""):
                        size += len(chunk)
                        digest.update(chunk)
                if expected.get(relative) != (size, digest.hexdigest()):
                    raise ValueError("Rollback staging integrity verification failed.")

        if actual != set(expected):
            raise ValueError("Rollback staging file inventory does not match its snapshot.")

    def prepare_rollback(
        self,
        capability: str,
        version: str,
    ) -> RollbackPreparation:
        """Create a verified rollback staging copy without activating it."""

        snapshot = self.verify_snapshot(capability, version)
        request_id = uuid.uuid4().hex
        request_root = self.base_dir / "rollback_staging" / snapshot.capability
        self._ensure_directory(request_root)

        request_dir = request_root / request_id
        request_dir.mkdir(mode=0o700)
        staging = request_dir / "artifact"
        staging.mkdir(mode=0o700)
        source = Path(snapshot.path)
        try:
            for current, dirs, filenames in os.walk(source, followlinks=False):
                current_path = Path(current)
                relative_dir = current_path.relative_to(source)
                destination_dir = staging / relative_dir
                for directory in dirs:
                    source_dir = current_path / directory
                    if source_dir.is_symlink():
                        raise ValueError("Snapshot contains a symbolic-link directory.")
                    (destination_dir / directory).mkdir(exist_ok=True)
                    os.chmod(destination_dir / directory, 0o755)
                for filename in filenames:
                    source_file = current_path / filename
                    if source_file == source / "manifest.json":
                        continue
                    if source_file.is_symlink() or not source_file.is_file():
                        raise ValueError("Snapshot contains an unsafe file.")
                    destination = destination_dir / filename
                    shutil.copyfile(source_file, destination)
                    os.chmod(destination, 0o644)

            for current, dirs, _filenames in os.walk(staging, topdown=False):
                for directory in dirs:
                    os.chmod(Path(current) / directory, 0o755)
                os.chmod(Path(current), 0o755)
            self._verify_staged_copy(source, staging)

            created_at = datetime.now(timezone.utc).isoformat()
            request = {
                "request_id": request_id,
                "capability": snapshot.capability,
                "version": snapshot.version,
                "digest": snapshot.digest,
                "staging_path": str(staging),
                "status": "pending_human_approval",
                "created_at": created_at,
            }
            request_path = request_dir / "rollback_request.json"
            with request_path.open("x", encoding="utf-8") as handle:
                json.dump(request, handle, indent=2, ensure_ascii=False)
                handle.flush()
                os.fsync(handle.fileno())

            return RollbackPreparation(**request)
        except Exception:
            shutil.rmtree(request_dir, ignore_errors=True)
            raise


artifact_store = ArtifactStore()
