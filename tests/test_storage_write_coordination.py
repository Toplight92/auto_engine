from __future__ import annotations

import threading
import time

import pytest

from app.core.storage_write_coordination import StorageWriteCoordinator
from app.memory.project_memory import ProjectMemory


def test_exclusive_pause_blocks_new_writers_until_resume(tmp_path):
    coordinator = StorageWriteCoordinator(
        tmp_path / "shared.lock",
        timeout_seconds=0.15,
    )

    assert coordinator.pause_writers() is True
    assert coordinator.writers_paused is True
    with pytest.raises(TimeoutError):
        with coordinator.writer():
            pytest.fail("writer entered while backup held the exclusive lock")

    coordinator.resume_writers()
    assert coordinator.writers_paused is False
    with coordinator.writer():
        pass


def test_pause_waits_for_existing_writer_to_finish(tmp_path):
    coordinator = StorageWriteCoordinator(
        tmp_path / "shared.lock",
        timeout_seconds=1.0,
    )
    entered = threading.Event()
    release = threading.Event()

    def active_writer():
        with coordinator.writer():
            entered.set()
            release.wait(timeout=2)

    worker = threading.Thread(target=active_writer)
    worker.start()
    assert entered.wait(timeout=1)

    result = []
    pauser = threading.Thread(target=lambda: result.append(coordinator.pause_writers()))
    pauser.start()
    time.sleep(0.1)
    assert pauser.is_alive()

    release.set()
    worker.join(timeout=1)
    pauser.join(timeout=1)
    assert result == [True]
    assert coordinator.writers_paused is True
    coordinator.resume_writers()


def test_resume_without_owned_pause_is_rejected(tmp_path):
    coordinator = StorageWriteCoordinator(tmp_path / "shared.lock")
    with pytest.raises(RuntimeError, match="not paused"):
        coordinator.resume_writers()


def test_all_coordinators_for_same_project_store_share_lock_path(tmp_path):
    projects = tmp_path / "projects"
    first = StorageWriteCoordinator.for_project_store(projects)
    second = StorageWriteCoordinator.for_project_store(projects)
    assert first.lock_path == second.lock_path


def test_project_memory_mutations_obey_shared_backup_pause(tmp_path, monkeypatch):
    lock_path = tmp_path / "engine-storage.lock"
    monkeypatch.setenv("AUTO_ENGINE_STORAGE_LOCK_FILE", str(lock_path))
    monkeypatch.setenv("AUTO_ENGINE_STORAGE_LOCK_TIMEOUT_SECONDS", "0.1")
    memory = ProjectMemory(tmp_path / "projects")
    backup_coordinator = StorageWriteCoordinator(lock_path, timeout_seconds=0.1)

    assert backup_coordinator.pause_writers() is True
    with pytest.raises(TimeoutError):
        memory.record_event("project-1", "must_wait")
    backup_coordinator.resume_writers()

    event = memory.record_event("project-1", "write_after_backup")
    assert event["event_type"] == "write_after_backup"
