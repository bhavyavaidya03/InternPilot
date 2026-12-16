from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import ensure_utc, utc_now
from app.models.application import Application
from app.models.job import JobListing
from app.models.productivity import FocusSession, FollowUp, Task
from app.schemas.productivity import (
    FocusSessionStartRequest,
    FocusSessionStopRequest,
    ProductivitySummaryResponse,
    TaskCreateRequest,
    TaskUpdateRequest,
)
from app.services.notification_service import create_notification

PRIORITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


class ProductivityNotFoundError(ValueError):
    """Raised when a task or focus session does not exist for the current user."""


class FocusRuleError(ValueError):
    """Raised when focus session rules (e.g., strict early-exit confirmation) are violated."""


def create_task(db: Session, *, user_id: str, payload: TaskCreateRequest) -> Task:
    task = Task(
        user_id=user_id,
        title=payload.title.strip(),
        description=payload.description,
        priority=payload.priority,
        status="todo",
        due_at=payload.due_at,
        remind_at=payload.remind_at,
        recurrence=payload.recurrence,
        application_id=payload.application_id,
        job_listing_id=payload.job_listing_id,
        depends_on_task_id=payload.depends_on_task_id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def list_tasks_ordered(db: Session, user_id: str) -> list[tuple[Task, bool]]:
    """Return tasks sorted by dependency readiness, priority, and due date."""
    tasks = list(
        db.scalars(select(Task).where(Task.user_id == user_id)).all()
    )
    by_id = {t.id: t for t in tasks}

    def is_blocked(t: Task) -> bool:
        if not t.depends_on_task_id:
            return False
        dep = by_id.get(t.depends_on_task_id)
        return dep is not None and dep.status != "completed"

    def sort_key(t: Task) -> tuple[int, int, int, float]:
        done_rank = 1 if t.status == "completed" else 0
        blocked_rank = 1 if is_blocked(t) else 0
        prio_rank = PRIORITY_RANK.get(t.priority, 2)
        due_ts = ensure_utc(t.due_at).timestamp() if t.due_at else float("inf")
        return (done_rank, blocked_rank, prio_rank, due_ts)

    ordered = sorted(tasks, key=sort_key)
    return [(t, is_blocked(t)) for t in ordered]


def update_task(
    db: Session,
    *,
    user_id: str,
    task_id: str,
    payload: TaskUpdateRequest,
) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if task is None:
        raise ProductivityNotFoundError("Task not found")

    prev_status = task.status
    data = payload.model_dump(exclude_unset=True)
    for field_name, value in data.items():
        setattr(task, field_name, value)

    if payload.status == "completed" and prev_status != "completed":
        now = utc_now()
        task.completed_at = now
        if task.recurrence in {"daily", "weekly"}:
            delta = timedelta(days=1 if task.recurrence == "daily" else 7)
            next_due = (ensure_utc(task.due_at) + delta) if task.due_at else (now + delta)
            next_rem = (ensure_utc(task.remind_at) + delta) if task.remind_at else None
            db.add(
                Task(
                    user_id=user_id,
                    title=task.title,
                    description=task.description,
                    priority=task.priority,
                    status="todo",
                    due_at=next_due,
                    remind_at=next_rem,
                    recurrence=task.recurrence,
                    application_id=task.application_id,
                    job_listing_id=task.job_listing_id,
                )
            )
    elif payload.status and payload.status != "completed":
        task.completed_at = None

    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, *, user_id: str, task_id: str) -> None:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.user_id == user_id))
    if task is None:
        raise ProductivityNotFoundError("Task not found")
    db.delete(task)
    db.commit()


def generate_application_tasks(db: Session, *, user_id: str) -> list[Task]:
    """Create actionable tasks from pending reviews and awaiting-approval applications."""
    created: list[Task] = []
    existing_titles = {
        t.title
        for t in db.scalars(
            select(Task).where(Task.user_id == user_id, Task.status != "completed")
        ).all()
    }

    pending_jobs = list(
        db.scalars(
            select(JobListing)
            .where(
                JobListing.user_id == user_id,
                JobListing.processing_status == "pending_review",
            )
            .limit(5)
        ).all()
    )
    for job in pending_jobs:
        title = f"Review pending opportunity: {job.title} ({job.company_name})"[:200]
        if title not in existing_titles:
            t = Task(
                user_id=user_id,
                job_listing_id=job.id,
                title=title,
                priority="high",
                due_at=utc_now() + timedelta(days=2),
            )
            db.add(t)
            created.append(t)
            existing_titles.add(title)

    awaiting_apps = list(
        db.scalars(
            select(Application)
            .where(
                Application.user_id == user_id,
                Application.status.in_(["awaiting_approval", "submission_failed"]),
            )
            .limit(5)
        ).all()
    )
    for app_rec in awaiting_apps:
        prefix = "Retry failed" if app_rec.status == "submission_failed" else "Complete"
        title = f"{prefix} application: {app_rec.job_title} ({app_rec.company_name})"[:200]
        if title not in existing_titles:
            t = Task(
                user_id=user_id,
                application_id=app_rec.id,
                title=title,
                priority="critical" if app_rec.status == "submission_failed" else "high",
                due_at=utc_now() + timedelta(days=1),
            )
            db.add(t)
            created.append(t)
            existing_titles.add(title)

    if created:
        db.commit()
        for t in created:
            db.refresh(t)
    return created


def process_due_task_reminders(db: Session, *, user_id: str | None = None) -> int:
    """Emit persistent notifications for due task reminders across worker restarts."""
    now = utc_now()
    stmt = select(Task).where(
        Task.status != "completed",
        Task.reminder_sent.is_(False),
        Task.remind_at.is_not(None),
        Task.remind_at <= now,
    )
    if user_id:
        stmt = stmt.where(Task.user_id == user_id)

    due_tasks = list(db.scalars(stmt).all())
    for t in due_tasks:
        create_notification(
            db,
            user_id=t.user_id,
            kind="info",
            title=f"Task Reminder ({t.priority}): {t.title}",
            message=t.description or "Scheduled task reminder is due.",
            resource_type="task",
            resource_id=t.id,
        )
        t.reminder_sent = True

    if due_tasks:
        db.commit()
    return len(due_tasks)


def start_focus_session(
    db: Session,
    *,
    user_id: str,
    payload: FocusSessionStartRequest,
) -> FocusSession:
    active = db.scalar(
        select(FocusSession).where(
            FocusSession.user_id == user_id,
            FocusSession.status == "active",
        )
    )
    if active is not None:
        raise FocusRuleError("An active focus session is already running.")

    now = utc_now()
    session = FocusSession(
        user_id=user_id,
        task_id=payload.task_id,
        title=payload.title.strip(),
        planned_minutes=payload.planned_minutes,
        strict_mode=payload.strict_mode,
        status="active",
        started_at=now,
        ends_at=now + timedelta(minutes=payload.planned_minutes),
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def stop_focus_session(
    db: Session,
    *,
    user_id: str,
    session_id: str,
    payload: FocusSessionStopRequest,
) -> FocusSession:
    session = db.scalar(
        select(FocusSession).where(
            FocusSession.id == session_id,
            FocusSession.user_id == user_id,
        )
    )
    if session is None:
        raise ProductivityNotFoundError("Focus session not found")
    if session.status != "active":
        raise FocusRuleError("Focus session is already ended.")

    now = utc_now()
    is_early = payload.outcome == "exited_early" or now < ensure_utc(session.ends_at)
    if session.strict_mode and is_early and not payload.confirm_early_exit:
        raise FocusRuleError(
            "Strict focus mode is active: confirm_early_exit=true is required to end early."
        )

    session.status = "exited_early" if (payload.outcome == "exited_early" or is_early) else "completed"
    session.ended_at = now
    session.exit_reason = payload.exit_reason
    db.commit()
    db.refresh(session)
    return session


def list_focus_sessions(db: Session, user_id: str) -> list[FocusSession]:
    stmt = (
        select(FocusSession)
        .where(FocusSession.user_id == user_id)
        .order_by(FocusSession.started_at.desc())
        .limit(25)
    )
    return list(db.scalars(stmt).all())


def get_productivity_summary(db: Session, user_id: str) -> ProductivitySummaryResponse:
    now = utc_now()
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    week_start = day_start - timedelta(days=7)

    tasks = list(db.scalars(select(Task).where(Task.user_id == user_id)).all())
    completed_today = sum(
        1 for t in tasks if t.completed_at and ensure_utc(t.completed_at) >= day_start
    )
    completed_week = sum(
        1 for t in tasks if t.completed_at and ensure_utc(t.completed_at) >= week_start
    )
    overdue = sum(
        1
        for t in tasks
        if t.status != "completed" and t.due_at and ensure_utc(t.due_at) < now
    )

    sessions = list(
        db.scalars(
            select(FocusSession).where(
                FocusSession.user_id == user_id,
                FocusSession.status != "active",
                FocusSession.ended_at.is_not(None),
            )
        ).all()
    )
    focus_today = 0
    focus_week = 0
    for s in sessions:
        ended = ensure_utc(s.ended_at)  # type: ignore[arg-type]
        started = ensure_utc(s.started_at)
        mins = max(0, int((ended - started).total_seconds() // 60))
        if ended >= day_start:
            focus_today += mins
        if ended >= week_start:
            focus_week += mins

    pending_followups = (
        db.scalar(
            select(func.count(FollowUp.id)).where(
                FollowUp.user_id == user_id,
                FollowUp.status.in_(["scheduled", "draft_ready"]),
            )
        )
        or 0
    )

    return ProductivitySummaryResponse(
        tasks_total=len(tasks),
        tasks_completed_today=completed_today,
        tasks_completed_week=completed_week,
        tasks_overdue=overdue,
        focus_minutes_today=focus_today,
        focus_minutes_week=focus_week,
        pending_follow_ups=pending_followups,
    )
