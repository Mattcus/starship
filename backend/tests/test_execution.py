from datetime import datetime, timedelta, timezone

from sqlmodel import SQLModel, Session, create_engine

from app.execution import finish_line, next_steps
from app.models import CalendarEvent, EventRule, CrewMember, Opportunity, OpportunitySource, Project, ProjectTask
from app.opportunity_intelligence import _opportunity_analyst
from app import notifications
from zoneinfo import ZoneInfo


def make_session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def test_finish_line_requires_explicit_deadline_and_scope_decisions():
    project = Project(id=1, title="A finite project", type="finite")
    assert finish_line(project, []) == {
        "project_id": 1, "title": "A finite project", "status": "idea",
        "deadline_status": "unknown", "scope_status": "unknown", "open_tasks": 0,
        "completed_tasks": 0,
        "missing": ["Confirm a deadline, or confirm there is no deadline.",
                    "Add finish tasks, or confirm the work is open-ended."],
        "complete": False,
    }


def test_finish_line_accepts_confirmed_no_deadline_and_open_ended_scope():
    project = Project(id=3, title="Sketchbook", type="finite", deadline_status="no_deadline", scope_status="open_ended")
    result = finish_line(project, [])
    assert result["complete"] is True
    assert result["missing"] == []


def test_finish_line_does_not_accept_an_empty_defined_task_list():
    project = Project(id=4, title="Release", type="finite", deadline_status="no_deadline", scope_status="defined")
    result = finish_line(project, [])
    assert result["complete"] is False
    assert result["missing"] == ["Add at least one finish-line task, or mark the scope open-ended."]


def test_next_steps_prioritize_urgent_calendar_and_task_records():
    now = datetime.now(timezone.utc)
    with make_session() as db:
        project = Project(title="Main project", status="active", priority="high")
        db.add(project)
        db.commit()
        db.refresh(project)
        local_today = now.astimezone(ZoneInfo(notifications.settings_for(db).timezone)).date()
        db.add(ProjectTask(project_id=project.id, title="Polish the build", due_date=local_today, status="todo"))
        db.add(CalendarEvent(external_key="event-1", uid="event-1", title="Commission review",
                             start_at=now + timedelta(hours=2), end_at=now + timedelta(hours=3),
                             synced_at=now))
        db.add(EventRule(title_key="commission review", title="Commission review", important=True))
        db.add(Opportunity(title="Grant close", deadline=(now + timedelta(days=2)).date(),
                           recommended_next_action="Finish the grant application"))
        db.commit()
        result = next_steps(db, now)
        assert result["calendar_fresh"] is True
        assert result["items"][0]["kind"] == "calendar"
        assert any(item["kind"] == "task" and item["title"] == "Polish the build" for item in result["items"])
        assert any(item["kind"] == "opportunity" and "Finish the grant application" in item["detail"] for item in result["items"])


def test_next_steps_marks_unsynced_calendar_as_unknown():
    with make_session() as db:
        result = next_steps(db, datetime.now(timezone.utc))
        assert result["calendar_fresh"] is False
        assert result["items"] == []
        assert result["empty_state"] is True


def test_opportunity_reviews_route_to_the_matching_crew_remit():
    with make_session() as db:
        db.add_all([CrewMember(name="Eleanor"), CrewMember(name="Clara"), CrewMember(name="Maya")])
        db.commit()
        press_source = OpportunitySource(name="Press opportunities", canonical_url="https://example.org/press",
                                         category="publicity")
        grant_source = OpportunitySource(name="Grant rounds", canonical_url="https://example.org/grants",
                                         category="funding")
        project_source = OpportunitySource(name="Production notes", canonical_url="https://example.org/production",
                                           category="general")
        assert _opportunity_analyst(db, press_source, {"title": "Podcast interview"}).name == "Clara"
        assert _opportunity_analyst(db, grant_source, {"title": "Creative grant"}).name == "Maya"
        assert _opportunity_analyst(db, project_source, {"title": "Project milestone"}).name == "Eleanor"
