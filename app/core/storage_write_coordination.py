"""Cross-process coordination for consistent Auto Engine storage snapshots.

Every mutating path must enter writer() using the same lock file. A backup
coordinator obtains pause_writers() exclusively, preventing new writes and
waiting for existing writers to finish across cooperating processes.
"""
from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

try:
    import fcntl
except ImportError:  # pragma: no cover - unsupported platforms fail closed
    fcntl = None


class StorageWriteCoordinator:
    """POSIX advisory shared/exclusive lock shared by all Auto Engine workers."""

    def __init__(self, lock_path: str | Path, *, timeout_seconds: float = 30.0) -> None:
        if fcntl is None:
            raise RuntimeError(
                "Cross-process storage coordination requires POSIX flock support; "
                "backup activation is disabled on this platform."
            )
        if timeout_seconds <= 0:
            raise ValueError("Lock timeout must be positive.")
        self.lock_path = Path(lock_path).expanduser().resolve()
        self.timeout_seconds = float(timeout_seconds)
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self._pause_guard = threading.Lock()
        self._pause_handle = None

    @classmethod
    def for_project_store(cls, projects_dir: str | Path) -> "StorageWriteCoordinator":
        configured = os.getenv("AUTO_ENGINE_STORAGE_LOCK_FILE")
        if configured:
            path = Path(configured).expanduser()
        else:
            path = Path(projects_dir).expanduser().resolve().parent / ".auto-engine-storage.lock"
        timeout = float(os.getenv("AUTO_ENGINE_STORAGE_LOCK_TIMEOUT_SECONDS", "30"))
        return cls(path, timeout_seconds=timeout)

    def _acquire(self, handle, operation: int) -> bool:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            try:
                fcntl.flock(handle.fileno(), operation | fcntl.LOCK_NB)
                return True
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    return False
                time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))

    @contextmanager
    def writer(self) -> Iterator[None]:
        """Hold a shared lock while a project or deliverable mutation is active."""
        handle = self.lock_path.open("a+b")
        try:
            if not self._acquire(handle, fcntl.LOCK_SH):
                raise TimeoutError("Timed out waiting for the storage writer gate.")
            yield
        finally:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()

    def pause_writers(self) -> bool:
        """Acquire and retain the exclusive lock until resume_writers is called."""
        with self._pause_guard:
            if self._pause_handle is not None:
                return True
            handle = self.lock_path.open("a+b")
            if not self._acquire(handle, fcntl.LOCK_EX):
                handle.close()
                return False
            self._pause_handle = handle
            return True

    def resume_writers(self) -> None:
        """Release the exclusive backup lock; safe to call only after a pause."""
        with self._pause_guard:
            handle = self._pause_handle
            if handle is None:
                raise RuntimeError("Storage writers were not paused by this coordinator.")
            self._pause_handle = None
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            finally:
                handle.close()

    @property
    def writers_paused(self) -> bool:
        with self._pause_guard:
            return self._pause_handle is not None
