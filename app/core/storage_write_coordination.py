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
from typing import Iterator

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows uses byte-range locking
    fcntl = None

try:
    import msvcrt
except ImportError:  # pragma: no cover
    msvcrt = None


class StorageWriteCoordinator:
    """Cross-process file lock shared by all Auto Engine workers."""

    def __init__(self, lock_path: str | Path, *, timeout_seconds: float = 30.0) -> None:
        if fcntl is None and msvcrt is None:
            raise RuntimeError("No supported cross-process file-locking backend is available.")
        if timeout_seconds <= 0:
            raise ValueError("Lock timeout must be positive.")
        self.lock_path = Path(lock_path).expanduser().resolve()
        self.timeout_seconds = float(timeout_seconds)
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path.touch(mode=0o600, exist_ok=True)
        if self.lock_path.stat().st_size == 0:
            with self.lock_path.open("r+b") as seed:
                seed.write(b"\\0")
        try:
            os.chmod(self.lock_path, 0o600)
        except OSError:
            pass
        self._pause_guard = threading.Lock()
        self._pause_handle = None
        # flock locks are tied to open file descriptions; nested opens in the
        # same thread would otherwise contend with the thread's own outer lock.
        self._writer_local = threading.local()

    @classmethod
    def for_project_store(cls, projects_dir: str | Path) -> "StorageWriteCoordinator":
        configured = os.getenv("AUTO_ENGINE_STORAGE_LOCK_FILE")
        if configured:
            path = Path(configured).expanduser()
        else:
            path = Path(projects_dir).expanduser().resolve() / ".storage-write.lock"
        timeout = float(os.getenv("AUTO_ENGINE_STORAGE_LOCK_TIMEOUT_SECONDS", "30"))
        return cls(path, timeout_seconds=timeout)

    def _acquire(self, handle, operation: int | None) -> bool:
        deadline = time.monotonic() + self.timeout_seconds
        while True:
            try:
                if fcntl is not None:
                    fcntl.flock(handle.fileno(), operation | fcntl.LOCK_NB)
                else:  # Windows serializes readers as well as writers, but remains process-safe.
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                return True
            except (BlockingIOError, OSError):
                if time.monotonic() >= deadline:
                    return False
                time.sleep(min(0.05, max(0.0, deadline - time.monotonic())))

    @contextmanager
    def writer(self) -> Iterator[None]:
        """Hold a shared lock while a project or deliverable mutation is active.

        Re-entering through another guarded ProjectMemory method on the same
        thread reuses the outer lock instead of opening a competing file lock.
        """
        depth = getattr(self._writer_local, "depth", 0)
        if depth:
            self._writer_local.depth = depth + 1
            try:
                yield
            finally:
                self._writer_local.depth -= 1
            return

        handle = self.lock_path.open("a+b")
        acquired = False
        try:
            acquired = self._acquire(
                handle, fcntl.LOCK_SH if fcntl is not None else None
            )
            if not acquired:
                raise TimeoutError("Timed out waiting for the storage writer gate.")
            self._writer_local.depth = 1
            yield
        finally:
            self._writer_local.depth = 0
            try:
                if acquired:
                    self._release(handle)
            finally:
                handle.close()

    def pause_writers(self) -> bool:
        """Acquire and retain the exclusive lock until resume_writers is called."""
        with self._pause_guard:
            if self._pause_handle is not None:
                return True
            handle = self.lock_path.open("a+b")
            if not self._acquire(handle, fcntl.LOCK_EX if fcntl is not None else None):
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
                self._release(handle)
            finally:
                handle.close()

    @staticmethod
    def _release(handle) -> None:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        else:  # pragma: no cover - Windows
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    @property
    def writers_paused(self) -> bool:
        with self._pause_guard:
            return self._pause_handle is not None
