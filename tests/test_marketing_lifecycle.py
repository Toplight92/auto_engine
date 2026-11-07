from app.core.lifecycle import ProjectLifecycle
from app.core.models import Project
from app.memory.project_memory import ProjectMemory


def test_marketing_handoff_completed():
    lifecycle = ProjectLifecycle()
    project = Project(
        project_id="marketing-lifecycle-test",
        title="Digital Marketing Test",
        project_type="digital_marketing",
    )

    lifecycle.mark_ready_for_final_review(project)
    lifecycle.mark_marketing_handoff_completed(project)

    assert project.status == lifecycle.MARKETING_HANDOFF_COMPLETED
    assert project.status in lifecycle.TERMINAL_STATES


def test_marketing_handoff_persists(tmp_path):
    memory = ProjectMemory(base_dir=tmp_path)
    lifecycle = ProjectLifecycle(project_memory=memory)

    project = Project(
        project_id="marketing-persistence-test",
        title="Digital Marketing Persistence Test",
        project_type="digital_marketing",
    )

    lifecycle.mark_ready_for_final_review(project)
    lifecycle.mark_marketing_handoff_completed(project)

    memory.save_project(project)
    loaded = memory.load_project(project.project_id)

    assert loaded["status"] == lifecycle.MARKETING_HANDOFF_COMPLETED
