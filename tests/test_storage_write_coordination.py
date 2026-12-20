from __future__ import annotations

import multiprocessing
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


def _hold_lock_in_child(lock_path, entered, release):
    child = StorageWriteCoordinator(lock_path, timeout_seconds=2.0)
    with child.writer():
        entered.set()
        release.wait(timeout=3.0)


def test_pause_waits_for_writer_in_another_process(tmp_path):
    lock_path = str(tmp_path / "multiprocess.lock")
    entered = multiprocessing.Event()
    release = multiprocessing.Event()
    child = multiprocessing.Process(
        target=_hold_lock_in_child,
        args=(lock_path, entered, release),
    )
    child.start()
    try:
        assert entered.wait(timeout=2)
        coordinator = StorageWriteCoordinator(lock_path, timeout_seconds=0.15)
        assert coordinator.pause_writers() is False
        release.set()
        child.join(timeout=2)
        assert child.exitcode == 0
        assert coordinator.pause_writers() is True
        coordinator.resume_writers()
    finally:
        release.set()
        child.join(timeout=2)
        if child.is_alive():
            child.terminate()
            child.join(timeout=1)

def test_save_project_can_reenter_guarded_event_write(tmp_path, monkeypatch):
    from app.core.models import Project

    monkeypatch.setenv(
        "AUTO_ENGINE_STORAGE_LOCK_FILE", str(tmp_path / "reentrant.lock")
    )
    memory = ProjectMemory(tmp_path / "projects")
    project = Project(project_id="project-reentrant", title="Reentrant write")

    saved_path = memory.save_project(project)

    assert saved_path.exists()
    assert memory.get_history("project-reentrant")[-1]["event_type"] == "project_saved"

