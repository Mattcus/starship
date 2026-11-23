"""Quick responses, the weekly review, opportunity work-back plans and sharing into Starship."""
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import capture, crew_life, quick_actions, weekly_review, widget, workback
from ..models import Nudge, Opportunity, WeeklyReview
from .common import require_auth, session_dep

log = logging.getLogger(__name__)
router = APIRouter()


class QuickRequest(BaseModel):
    action: str = Field(max_length=60)


class CaptureRequest(BaseModel):
    url: str = Field(default="", max_length=4000)
    text: str = Field(default="", max_length=20000)


def _nudge(session: Session, nudge_id: int) -> Nudge:
    nudge = session.get(Nudge, nudge_id)
    if nudge is None:
        raise HTTPException(404, "Reminder not found")
    return nudge


@router.get("/api/nudges/{nudge_id}/quick", dependencies=[Depends(require_auth)])
def quick_options(nudge_id: int, session: Session = Depends(session_dep)):
    return quick_actions.options(session, _nudge(session, nudge_id))


@router.post("/api/nudges/{nudge_id}/quick", dependencies=[Depends(require_auth)])
def quick_respond(nudge_id: int, body: QuickRequest, session: Session = Depends(session_dep)):
    try:
        return quick_actions.perform(session, _nudge(session, nudge_id), body.action)
    except ValueError as exc:
        session.rollback()
        raise HTTPException(409, str(exc)) from exc


@router.get("/api/weekly-reviews", dependencies=[Depends(require_auth)])
def weekly_reviews(limit: int = 8, session: Session = Depends(session_dep)):
    rows = session.exec(select(WeeklyReview).order_by(WeeklyReview.week_key.desc()).limit(min(limit, 52))).all()
    return [weekly_review.review_json(row) for row in rows]


@router.post("/api/weekly-reviews/generate", dependencies=[Depends(require_auth)])
async def generate_weekly_review(session: Session = Depends(session_dep)):
    return weekly_review.review_json(await weekly_review.generate(session, end_day=crew_life.local_today(session)))


@router.post("/api/opportunities/{opportunity_id}/workback", dependencies=[Depends(require_auth)])
async def opportunity_workback(opportunity_id: int, background_tasks: BackgroundTasks, session: Session = Depends(session_dep)):
    opportunity = session.get(Opportunity, opportunity_id)
    if opportunity is None:
        raise HTTPException(404, "Opportunity not found")
    try:
        result = await workback.plan(session, opportunity)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    background_tasks.add_task(workback.draft_pitch_if_missing, opportunity_id)
    return result


@router.get("/api/capture/status", dependencies=[Depends(require_auth)])
def capture_status(session: Session = Depends(session_dep)):
    return {"enabled": capture.enabled(session)}


@router.post("/api/capture/token", dependencies=[Depends(require_auth)])
def capture_token(session: Session = Depends(session_dep)):
    return {"token": capture.new_token(session), "enabled": True}


@router.delete("/api/capture/token", dependencies=[Depends(require_auth)])
def capture_revoke(session: Session = Depends(session_dep)):
    capture.revoke(session)
    return {"enabled": False}


@router.post("/api/capture", status_code=202)
async def capture_item(body: CaptureRequest, background_tasks: BackgroundTasks, authorization: str = Header(default=""),
                       session: Session = Depends(session_dep)):
    """For the Share Sheet shortcut, so it signs in with its own key and replies before the slow reading starts."""
    if not capture.token_valid(session, authorization.removeprefix("Bearer ").strip()):
        raise HTTPException(401, "That Starship share key isn't valid.")
    url, text = capture.split_input(body.url, body.text)
    if not url and not text:
        raise HTTPException(422, "Nothing was shared.")
    background_tasks.add_task(capture.process, url, text)
    return {"status": "received", "message": "Sent to Starship. You'll get a notification when it's in your pipeline."}


# ---- Home screen widget (Scriptable) ----
@router.get("/api/widget/status", dependencies=[Depends(require_auth)])
def widget_status(session: Session = Depends(session_dep)):
    return widget.status(session)


@router.post("/api/widget/key", dependencies=[Depends(require_auth)])
def widget_key(request: Request, session: Session = Depends(session_dep)):
    token = widget.new_token(session)
    address = widget.phone_address(str(request.base_url))
    return {"address": address, "script": widget.script(address, token), **widget.status(session)}


@router.delete("/api/widget/key", status_code=204, dependencies=[Depends(require_auth)])
def widget_revoke(session: Session = Depends(session_dep)):
    widget.revoke(session)


@router.get("/api/widget")
def widget_summary(authorization: str = Header(default=""), session: Session = Depends(session_dep)):
    """Read with the widget key rather than a sign-in, since a widget can't sign in."""
    if not widget.token_valid(session, authorization.removeprefix("Bearer ").strip()):
        raise HTTPException(401, "This widget key isn't valid. Make a new one in Starship's Settings.")
    return widget.summary(session)
