"""The path to leaving the day job: where Marcus stands, whether he's on pace, and what would move it most."""
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from . import applications, crew_life, schedule
from .models import FinancialProfile, Goal, Invoice, Opportunity, PastIncome, Project, ProjectTask, ReceivedIncome

# Rough chances of an opportunity paying off at each stage, used until there are enough real results to learn from.
STAGE_ODDS = {"new": .05, "interested": .10, "drafting": .20, "applied": .30, "follow_up": .40}
OWN_RESULTS_NEEDED = 5
FORECAST_MONTHS = 12
WON_COUNTS_FOR_DAYS = 90
# A figure read from a listing is often a funding ceiling, so it's capped for ranking and left out of the forecast until Marcus confirms it.
LISTED_VALUE_CAP_CENTS = 2000000
ON_PACE_MARGIN = .1


def _month(day: date) -> str:
    return day.strftime("%Y-%m")


def _add_months(day: date, months: int) -> date:
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def history(session: Session, today: date, months: int = 12) -> list[dict]:
    """Monthly creative income: what's logged in Starship, plus totals entered for before it was tracked."""
    first = _add_months(today.replace(day=1), -(months - 1))
    totals = {_month(_add_months(first, index)): {"logged": 0, "entered": 0} for index in range(months)}
    for row in session.exec(select(ReceivedIncome).where(ReceivedIncome.received_on >= first)).all():
        if _month(row.received_on) in totals:
            totals[_month(row.received_on)]["logged"] += row.amount_cents
    for row in session.exec(select(PastIncome)).all():
        if row.month in totals:
            totals[row.month]["entered"] = row.amount_cents
    return [{"month": month, "logged_cents": value["logged"], "entered_cents": value["entered"], "total_cents": value["logged"] + value["entered"]}
            for month, value in totals.items()]


def _standing(session: Session, today: date, profile: FinancialProfile | None) -> dict:
    months = history(session, today)
    has_records = any(row["total_cents"] for row in months)
    recent = months[-4:-1]
    if has_records:
        recent_avg = round(sum(row["total_cents"] for row in recent) / len(recent))
        year_avg = round(sum(row["total_cents"] for row in months[:-1]) / (len(months) - 1))
        return {"months": months, "current_cents": recent_avg, "year_average_cents": year_avg, "basis": "records"}
    estimate = round((profile.creative_monthly_income or 0) * 100) if profile else 0
    return {"months": months, "current_cents": estimate, "year_average_cents": estimate, "basis": "estimate" if estimate else "none"}


def _odds(session: Session) -> tuple[dict, str]:
    results = applications.results(session)
    if results["decided"] < OWN_RESULTS_NEEDED:
        return STAGE_ODDS, "starting assumptions"
    # Scale every stage so that "applied" matches Marcus's real success rate.
    scale = (results["won"] / results["decided"]) / STAGE_ODDS["applied"]
    return {stage: min(.95, odds * scale) for stage, odds in STAGE_ODDS.items()}, f"your own {results['decided']} results"


def opportunity_value(item: Opportunity) -> tuple[int | None, bool]:
    if item.expected_value_cents:
        return item.expected_value_cents, False
    guess = applications.value_from_text(item.compensation)
    return guess, bool(guess)


def _forecast(session: Session, today: date, baseline_cents: int, target_cents: int | None) -> dict:
    first = today.replace(day=1)
    months = [{"month": _month(_add_months(first, index)), "secured_cents": baseline_cents, "planned_cents": 0, "possible_cents": 0, "items": []} for index in range(FORECAST_MONTHS)]
    by_month = {row["month"]: row for row in months}

    def add(day: date, bucket: str, cents: int, label: str):
        row = by_month.get(_month(max(day, today)))
        if row:
            row[bucket] += cents
            row["items"].append(label)

    for invoice in session.exec(select(Invoice).where(Invoice.status == "sent")).all():
        add(invoice.due_on or today, "secured_cents", invoice.amount_cents, invoice.title)
    for item in session.exec(select(Opportunity).where(Opportunity.closed_reason == "won", Opportunity.outcome_value_cents.is_not(None))).all():
        if item.outcome_on and (today - item.outcome_on).days <= WON_COUNTS_FOR_DAYS:
            add(item.outcome_on + timedelta(days=30), "secured_cents", item.outcome_value_cents, item.title)
    for project in session.exec(select(Project).where(Project.expected_income_cents.is_not(None), Project.status.not_in(["done", "archived"]))).all():
        start = project.expected_income_on or project.deadline or today
        if project.income_repeats_monthly:
            for row in months:
                if row["month"] >= _month(start):
                    row["planned_cents"] += project.expected_income_cents
                    row["items"].append(project.title)
        else:
            add(start, "planned_cents", project.expected_income_cents, project.title)
    odds, odds_source = _odds(session)
    unconfirmed = 0
    for item in session.exec(select(Opportunity).where(Opportunity.pipeline_stage.in_(list(STAGE_ODDS)))).all():
        value, listed_only = opportunity_value(item)
        if listed_only:
            unconfirmed += 1
        elif value:
            pays_on = (item.deadline or today) + timedelta(days=60)
            add(pays_on, "possible_cents", round(value * odds[item.pipeline_stage]), item.title)

    # Reaching the target means staying there on income you can count on: chances and one-off spikes don't count.
    reaches = None
    if target_cents:
        for index in range(2, len(months)):
            if all(sum(row["secured_cents"] + row["planned_cents"] for row in months[later - 2:later + 1]) / 3 >= target_cents for later in range(index, len(months))):
                reaches = months[index]["month"]
                break
    return {"months": months, "reaches_target_month": reaches, "odds": odds, "odds_source": odds_source, "unconfirmed_values": unconfirmed}


def _pace(profile: FinancialProfile | None, current: int, target: int | None, today: date) -> dict:
    if not profile or not profile.leave_by or not target:
        return {"status": "no_date", "expected_cents": None, "monthly_step_cents": None, "months_left": None}
    start_on = profile.pace_start_on or today
    start_cents = profile.pace_start_cents if profile.pace_start_cents is not None else current
    months_left = max(0, (profile.leave_by.year - today.year) * 12 + profile.leave_by.month - today.month)
    total_days = max(1, (profile.leave_by - start_on).days)
    elapsed = min(total_days, max(0, (today - start_on).days))
    expected = round(start_cents + (target - start_cents) * elapsed / total_days)
    status = "ahead" if current > expected * (1 + ON_PACE_MARGIN) and elapsed else "behind" if current < expected * (1 - ON_PACE_MARGIN) else "on_pace"
    return {"status": status, "expected_cents": expected, "monthly_step_cents": round((target - current) / months_left) if months_left and target > current else None,
            "months_left": months_left}


def movers(session: Session, today: date, limit: int = 8) -> list[dict]:
    """What would close the gap most, for the hours it takes. Things with no dollar figure come after, asking for one."""
    now = datetime.now(timezone.utc)
    checks = applications.time_checks(session, now, today)
    odds, _ = _odds(session)
    rows = []
    for invoice in session.exec(select(Invoice).where(Invoice.status == "sent", Invoice.due_on < today)).all():
        rows.append({"kind": "invoice", "id": invoice.id, "title": f"Chase: {invoice.title}", "why": "Already earned and overdue.",
                     "value_cents": invoice.amount_cents, "hours": .25, "score": 10 ** 9 + invoice.amount_cents, "verdict": "fits"})
    seen = set()
    for item in session.exec(select(Opportunity).where(Opportunity.pipeline_stage.in_(applications.STILL_APPLYING))).all():
        name = schedule.rule_key(item.title)
        if name in seen:
            continue
        seen.add(name)
        value, guessed = opportunity_value(item)
        check = checks.get(item.id, {})
        hours = item.estimated_effort_hours
        closes = f"Closes {item.deadline:%-d %b}" if item.deadline else "No closing date"
        if not value:
            why = f"{closes}. Add what it pays to compare it."
            score = -1000 + (item.opportunity_fit_score or 0)
        else:
            chance = odds[item.pipeline_stage]
            weighted = min(value, LISTED_VALUE_CAP_CENTS) * chance if guessed else value * chance
            score = weighted / max(hours or 20, 1) / 100
            amount = f"The listing mentions ${value / 100:,.0f}, which may be a maximum" if guessed else f"Your figure: ${value / 100:,.0f}"
            why = f"{closes}. {amount}. About {chance:.0%} chance at this stage."
        if check.get("verdict") == "no":
            score -= 10000
            why += f" About {hours:g}h needed, {check.get('free'):g}h free before it closes."
        elif check.get("verdict") == "tight":
            why += " Time would be tight."
        rows.append({"kind": "opportunity", "id": item.id, "title": item.title, "why": why, "value_cents": value, "hours": hours, "score": score,
                     "verdict": check.get("verdict"), "needs_value": not value})
    open_tasks: dict[int, list[ProjectTask]] = {}
    for task in session.exec(select(ProjectTask).where(ProjectTask.status.in_(["todo", "in_progress"])).order_by(ProjectTask.id)).all():
        if not schedule.is_fixed(task):
            open_tasks.setdefault(task.project_id, []).append(task)
    for project in session.exec(select(Project).where(Project.status == "active")).all():
        tasks = open_tasks.get(project.id, [])
        if not tasks:
            continue
        next_task = next((task for task in tasks if task.status == "in_progress"), tasks[0])
        if project.expected_income_cents:
            hours = sum((task.estimate_minutes or 60) for task in tasks) / 60
            score = project.expected_income_cents / max(hours, 1) / 100
            why = f"Expected ${project.expected_income_cents / 100:,.0f}{' a month' if project.income_repeats_monthly else ''}. Next: {next_task.title}."
            rows.append({"kind": "project", "id": project.id, "title": project.title, "why": why, "value_cents": project.expected_income_cents, "hours": round(hours, 1), "score": score, "verdict": None})
        else:
            rows.append({"kind": "project", "id": project.id, "title": project.title, "why": f"Next: {next_task.title}. Add what it could earn to compare it.",
                         "value_cents": None, "hours": None, "score": -2000, "verdict": None, "needs_value": True})
    rows.sort(key=lambda row: -row["score"])
    return [{key: value for key, value in row.items() if key != "score"} for row in rows[:limit]]


def summary(session: Session, today: date | None = None) -> dict:
    today = today or crew_life.local_today(session)
    profile = session.get(FinancialProfile, 1)
    goal = session.exec(select(Goal).where(Goal.tracks == "monthly_income", Goal.status == "active")).first()
    target = round(profile.replacement_income_target * 100) if profile and profile.replacement_income_target else None
    if target is None and goal and goal.target_value:
        target = round(goal.target_value * 100)
    standing = _standing(session, today, profile)
    current = standing["current_cents"]
    first_step = None
    if profile and profile.desired_employment_fraction and profile.current_monthly_income and 0 < profile.desired_employment_fraction < 1:
        first_step = {"fraction": profile.desired_employment_fraction,
                      "cents": round(profile.current_monthly_income * 100 * (1 - profile.desired_employment_fraction))}
    forecast = _forecast(session, today, standing["year_average_cents"], target)
    now = datetime.now(timezone.utc)
    available = schedule.Availability(session, now, today + timedelta(days=30))
    focus = schedule.focus_on(available.focus, today)
    gaps = []
    if not target:
        gaps.append("Set your monthly target.")
    if not profile or not profile.leave_by:
        gaps.append("Choose a date you'd like to leave by, so Starship can tell you if you're on pace.")
    if standing["basis"] != "records":
        gaps.append("Add your creative income for the last 12 months below. Until then this rests on a single estimate.")
    if not session.exec(select(Project).where(Project.expected_income_cents.is_not(None))).first():
        gaps.append("Add what your projects could earn (edit a project → Expected income).")
    return {
        "today": today.isoformat(), "target_cents": target, "current_cents": current, "basis": standing["basis"],
        "year_average_cents": standing["year_average_cents"], "progress_percent": min(100, round(current * 100 / target)) if target else None,
        "gap_cents": max(0, target - current) if target else None, "first_step": first_step,
        "monthly_expenses_cents": round(profile.monthly_expenses * 100) if profile and profile.monthly_expenses else None,
        "day_job_income_cents": round(profile.current_monthly_income * 100) if profile and profile.current_monthly_income else None,
        "leave_by": profile.leave_by.isoformat() if profile and profile.leave_by else None,
        "pace": _pace(profile, current, target, today), "history": standing["months"], "forecast": forecast,
        "movers": movers(session, today), "gaps": gaps, "results": applications.results(session),
        "free_hours_next_30": available.free_hours(today, today + timedelta(days=30)),
        "focus": [{"project": project.title, "until": project.focus_until.isoformat() if project.focus_until else None} for project in focus],
    }


def brief(session: Session) -> str:
    """One line for the crew's context, so advice is grounded in the real goal."""
    today = crew_life.local_today(session)
    profile = session.get(FinancialProfile, 1)
    if not profile or not profile.replacement_income_target:
        return ""
    standing = _standing(session, today, profile)
    target = round(profile.replacement_income_target * 100)
    pace = _pace(profile, standing["current_cents"], target, today)
    line = f"Path to leaving the day job: creative income about ${standing['current_cents'] / 100:,.0f} a month against a ${target / 100:,.0f} target"
    if profile.leave_by:
        line += f"; wants to leave by {profile.leave_by.isoformat()} and is {pace['status'].replace('_', ' ')}"
    return line + ". When priorities compete, favour what closes that gap, without ignoring his health."
