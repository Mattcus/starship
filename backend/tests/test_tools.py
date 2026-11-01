from sqlmodel import SQLModel, Session, create_engine

from app.models import CrewMember, Project, ProjectTask
from app.tools import create_crew_member, create_project, create_project_task, delete_project, list_project_tasks, list_projects, update_crew_member, update_project, update_project_task


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_project_create_update_and_delete():
    with make_session() as db:
        # Match the complete payload sent by the manual project form.
        created = create_project(db, Project(
            title="Write proposal", description="", type="finite", category="General",
            status="idea", progress=0, deadline=None, deadline_status="unknown",
            scope_status="unknown", cadence="", priority="medium", tags="", notes="",
        ))
        assert created.id is not None
        updated = update_project(db, created.id, {"status": "active", "progress": 25})
        assert updated and updated.status == "active" and updated.progress == 25
        assert list_projects(db)[0].title == "Write proposal"
        assert delete_project(db, created.id)
        assert list_projects(db) == []


def test_project_tasks_can_be_added_updated_and_listed():
    with make_session() as db:
        project = create_project(db, Project(title="Make a game"))
        task = create_project_task(db, project.id, ProjectTask(title="Build the prototype"))
        assert list_project_tasks(db, project.id)[0].title == "Build the prototype"
        updated = update_project_task(db, task.id, {"status": "done"})
        assert updated and updated.status == "done"


def test_crew_member_update():
    with make_session() as db:
        member = create_crew_member(db, CrewMember(name="Mira", role="Planner"))
        updated = update_crew_member(db, member.id, {"role": "Navigator", "active": False})
        assert updated and updated.role == "Navigator" and updated.active is False
