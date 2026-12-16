from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models.application import Application
from app.models.automation import (
    AutomationSchedule,
    BackgroundTask,
    WorkerHeartbeat,
)
from app.models.company import RecruiterContact
from app.models.evaluation import JobMatch
from app.models.job import JobListing
from app.models.user import User
from app.schemas.application import ApplicationPrepareRequest
from app.schemas.automation import (
    AutomationScheduleCreateRequest,
    AutomationStatusResponse,
    BackgroundTaskCreateRequest,
)
from app.schemas.email import EmailDraftGenerateRequest, EmailDraftSendRequest
from app.schemas.jobs import ConnectorDiscoveryRequest
from app.services.application_service import prepare_application
from app.services.audit_service import record_audit_event
from app.services.email_service import generate_application_draft, send_draft
from app.services.followup_service import process_due_followups
from app.services.gmail_service import get_gmail_status
from app.services.job_discovery_service import refresh_job_freshness, run_connector_discovery
from app.services.matching_service import evaluate_job_for_user
from app.services.notification_service import count_unread_notifications, create_notification
from app.services.productivity_service import process_due_task_reminders
from app.services.profile_service import get_or_create_preferences

TaskHandler = Callable[[Session, BackgroundTask], dict[str, Any]]


def enqueue_task(
    db: Session,
    *,
    user_id: str | None,
    payload: BackgroundTaskCreateRequest,
) -> tuple[BackgroundTask, bool]:
    """Enqueue a durable background task idempotently."""
    if payload.idempotency_key:
        existing = db.scalar(
            select(BackgroundTask).where(
                BackgroundTask.idempotency_key == payload.idempotency_key
            )
        )
        if existing is not None:
            return existing, False

    task = BackgroundTask(
        user_id=user_id,
        task_type=payload.task_type,
        idempotency_key=payload.idempotency_key,
        payload=payload.payload,
        status="queued",
        max_attempts=payload.max_attempts,
        run_after=utc_now(),
    )
    db.add(task)
    db.flush()

    record_audit_event(
        db,
        user_id=user_id,
        action="automation.task_enqueue",
        resource_type="background_task",
        resource_id=task.id,
        details={"task_type": task.task_type},
    )
    db.commit()
    db.refresh(task)
    return task, True


def retry_dead_letter_task(db: Session, *, user_id: str, task_id: str) -> BackgroundTask:
    """Re-queue a dead-lettered or failed task manually."""
    task = db.scalar(
        select(BackgroundTask).where(
            BackgroundTask.id == task_id,
            BackgroundTask.user_id == user_id,
        )
    )
    if task is None:
        raise ValueError("Task not found")
    if task.status not in {"dead_letter", "cancelled"}:
        raise ValueError(f"Task in status '{task.status}' cannot be manually retried.")

    task.status = "queued"
    task.attempts = 0
    task.last_error = None
    task.run_after = utc_now()
    task.locked_by = None
    task.locked_at = None
    db.commit()
    db.refresh(task)
    return task


def record_worker_heartbeat(
    db: Session,
    *,
    worker_id: str,
    status: str = "healthy",
    current_task_id: str | None = None,
    processed_increment: int = 0,
    details: dict[str, Any] | None = None,
) -> WorkerHeartbeat:
    hb = db.scalar(select(WorkerHeartbeat).where(WorkerHeartbeat.worker_id == worker_id))
    now = utc_now()
    if hb is None:
        hb = WorkerHeartbeat(
            worker_id=worker_id,
            status=status,
            last_seen_at=now,
            current_task_id=current_task_id,
            processed_count=processed_increment,
            details=details or {},
        )
        db.add(hb)
    else:
        hb.status = status
        hb.last_seen_at = now
        hb.current_task_id = current_task_id
        hb.processed_count += processed_increment
        if details is not None:
            hb.details = details
    db.commit()
    db.refresh(hb)
    return hb


def recover_stale_tasks(db: Session, *, stale_seconds: int = 300) -> int:
    """Recover tasks stuck in 'running' after an abrupt worker crash/restart."""
    now = utc_now()
    cutoff = now - timedelta(seconds=stale_seconds)
    stale_tasks = list(
        db.scalars(
            select(BackgroundTask).where(
                BackgroundTask.status == "running",
                BackgroundTask.locked_at.is_not(None),
                BackgroundTask.locked_at < cutoff,
            )
        ).all()
    )
    recovered = 0
    for task in stale_tasks:
        task.locked_by = None
        task.locked_at = None
        if task.attempts >= task.max_attempts:
            task.status = "dead_letter"
            task.last_error = "Worker lock expired after max attempts."
            if task.user_id:
                create_notification(
                    db,
                    user_id=task.user_id,
                    kind="task_failed",
                    title=f"Background task failed: {task.task_type}",
                    message=task.last_error,
                    resource_type="background_task",
                    resource_id=task.id,
                )
        else:
            backoff = min(300, 5 * (2 ** max(0, task.attempts - 1)))
            task.status = "retry_scheduled"
            task.run_after = now + timedelta(seconds=backoff)
            task.last_error = "Recovered from stale worker lock."
        recovered += 1

    if recovered:
        db.commit()
    return recovered


def claim_next_task(db: Session, *, worker_id: str) -> BackgroundTask | None:
    """Atomically claim the next due queued or retry_scheduled task."""
    now = utc_now()
    candidates = list(
        db.scalars(
            select(BackgroundTask)
            .where(
                BackgroundTask.status.in_(["queued", "retry_scheduled"]),
                BackgroundTask.run_after <= now,
            )
            .order_by(BackgroundTask.run_after.asc(), BackgroundTask.created_at.asc())
            .limit(5)
        ).all()
    )

    for candidate in candidates:
        res = db.execute(
            update(BackgroundTask)
            .where(
                BackgroundTask.id == candidate.id,
                BackgroundTask.status.in_(["queued", "retry_scheduled"]),
            )
            .values(
                status="running",
                locked_by=worker_id,
                locked_at=now,
                attempts=candidate.attempts + 1,
            )
        )
        if res.rowcount == 1:
            db.commit()
            db.refresh(candidate)
            return candidate
        db.rollback()
    return None


def _run_discover_jobs(db: Session, task: BackgroundTask) -> dict[str, Any]:
    if not task.user_id:
        raise ValueError("discover_jobs task requires user_id")
    req = ConnectorDiscoveryRequest(**task.payload)
    fetched, created, dedup, _ = run_connector_discovery(
        db, user_id=task.user_id, payload=req
    )
    if created > 0:
        create_notification(
            db,
            user_id=task.user_id,
            kind="discovery_complete",
            title=f"Discovered {created} new opportunity(s)",
            message=f"Connector '{req.connector}' fetched {fetched} listing(s): {created} new, {dedup} deduplicated.",
            resource_type="connector",
            resource_id=req.connector,
        )
        db.commit()
    return {"fetched": fetched, "created": created, "deduplicated": dedup}


def _run_evaluate_pending(db: Session, task: BackgroundTask) -> dict[str, Any]:
    if not task.user_id:
        raise ValueError("evaluate_pending_jobs requires user_id")
    jobs = list(
        db.scalars(
            select(JobListing).where(
                JobListing.user_id == task.user_id,
                JobListing.processing_status == "discovered",
            )
        ).all()
    )
    for job in jobs:
        evaluate_job_for_user(db, user_id=task.user_id, job=job)
    return {"evaluated": len(jobs)}


def _run_check_freshness(db: Session, task: BackgroundTask) -> dict[str, Any]:
    if not task.user_id:
        raise ValueError("check_freshness requires user_id")
    jobs = list(
        db.scalars(
            select(JobListing).where(
                JobListing.user_id == task.user_id,
                JobListing.freshness_status == "active",
            )
        ).all()
    )
    checked = 0
    for job in jobs:
        refresh_job_freshness(
            db,
            user_id=task.user_id,
            job_id=job.id,
            check_remote_url=bool(task.payload.get("check_remote_url", False)),
        )
        checked += 1
    return {"checked": checked}


def run_autonomous_pipeline_for_user(
    db: Session,
    *,
    user_id: str,
    gmail_client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Execute Module G persistent workflow honoring pause & user authorization rules."""
    prefs = get_or_create_preferences(db, user_id)
    if prefs.automation_paused:
        return {"skipped": True, "reason": "automation_paused"}

    user = db.scalar(select(User).where(User.id == user_id))
    if user is None or not user.is_active:
        return {"skipped": True, "reason": "user_inactive"}

    # Step 1: Evaluate newly discovered jobs
    discovered = list(
        db.scalars(
            select(JobListing).where(
                JobListing.user_id == user_id,
                JobListing.processing_status == "discovered",
            )
        ).all()
    )
    for job in discovered:
        evaluate_job_for_user(db, user_id=user_id, job=job)

    pending_review_count = (
        db.scalar(
            select(func.count(JobListing.id)).where(
                JobListing.user_id == user_id,
                JobListing.processing_status == "pending_review",
            )
        )
        or 0
    )

    if prefs.automation_mode == "review":
        if discovered and pending_review_count > 0:
            create_notification(
                db,
                user_id=user_id,
                kind="approval_required",
                title=f"{pending_review_count} job(s) awaiting review",
                message="Review mode active: evaluated new opportunities without preparing or submitting applications.",
            )
            db.commit()
        return {
            "mode": "review",
            "evaluated": len(discovered),
            "prepared": 0,
            "submitted": 0,
        }

    # Step 2: Prepare eligible, verified opportunities
    eligible_jobs = list(
        db.scalars(
            select(JobListing).where(
                JobListing.user_id == user_id,
                JobListing.processing_status == "eligible",
                JobListing.verification_status == "verified_high_confidence",
                JobListing.freshness_status == "active",
            )
        ).all()
    )

    prepared_count = 0
    submitted_count = 0
    gmail_connected = bool(get_gmail_status(db, user_id).get("connected"))

    for job in eligible_jobs:
        match = db.scalar(
            select(JobMatch).where(
                JobMatch.user_id == user_id,
                JobMatch.job_listing_id == job.id,
            )
        )
        if match is None or not match.eligibility_passed:
            continue

        existing_app = db.scalar(
            select(Application).where(
                Application.user_id == user_id,
                Application.job_listing_id == job.id,
            )
        )
        if existing_app is not None and existing_app.status == "submitted":
            continue

        if existing_app is None:
            app_record = prepare_application(
                db,
                user=user,
                payload=ApplicationPrepareRequest(job_listing_id=job.id),
            )
            prepared_count += 1
        else:
            app_record = existing_app

        # Approval mode stops after preparing
        if prefs.automation_mode == "approval":
            continue

        # Rule-based autonomous mode: strict safety gates!
        can_auto_submit = (
            prefs.automation_mode == "autonomous"
            and prefs.autonomous_enabled
            and not prefs.require_approval_before_send
            and match.match_score >= prefs.min_match_score_for_auto
            and not (app_record.prepared_payload.get("missing_fields") or [])
            and app_record.application_method == "email"
            and gmail_connected
            and app_record.recruiter_contact_id is not None
        )
        if not can_auto_submit:
            continue

        contact = db.scalar(
            select(RecruiterContact).where(
                RecruiterContact.id == app_record.recruiter_contact_id,
                RecruiterContact.user_id == user_id,
            )
        )
        if contact is None or contact.verification_status != "verified_official":
            continue

        draft = generate_application_draft(
            db,
            user=user,
            payload=EmailDraftGenerateRequest(
                job_listing_id=job.id,
                application_id=app_record.id,
                recruiter_contact_id=contact.id,
            ),
        )
        send_draft(
            db,
            user_id=user_id,
            draft_id=draft.id,
            payload=EmailDraftSendRequest(
                user_approved_send=True,
                idempotency_key=f"auto-{user_id}-{job.id}",
            ),
            client=gmail_client,
        )
        submitted_count += 1

    if prepared_count > 0 and prefs.automation_mode == "approval":
        create_notification(
            db,
            user_id=user_id,
            kind="approval_required",
            title=f"{prepared_count} application(s) ready for approval",
            message="Applications were prepared and are waiting for your approval before sending.",
        )
        db.commit()
    elif submitted_count > 0:
        create_notification(
            db,
            user_id=user_id,
            kind="application_update",
            title=f"Submitted {submitted_count} autonomous application(s)",
            message="Rule-based autonomous workflow submitted eligible, verified email applications.",
        )
        db.commit()

    return {
        "mode": prefs.automation_mode,
        "evaluated": len(discovered),
        "prepared": prepared_count,
        "submitted": submitted_count,
    }


def _run_autonomous_pipeline_task(db: Session, task: BackgroundTask) -> dict[str, Any]:
    if not task.user_id:
        raise ValueError("run_autonomous_pipeline requires user_id")
    return run_autonomous_pipeline_for_user(db, user_id=task.user_id)


def _run_followups_and_reminders_task(db: Session, task: BackgroundTask) -> dict[str, Any]:
    followups = process_due_followups(db, user_id=task.user_id)
    reminders = process_due_task_reminders(db, user_id=task.user_id)
    return {**followups, "reminders_sent": reminders}


DEFAULT_TASK_HANDLERS: dict[str, TaskHandler] = {
    "discover_jobs": _run_discover_jobs,
    "evaluate_pending_jobs": _run_evaluate_pending,
    "check_freshness": _run_check_freshness,
    "run_autonomous_pipeline": _run_autonomous_pipeline_task,
    "process_followups_and_reminders": _run_followups_and_reminders_task,
}


def process_task(
    db: Session,
    task: BackgroundTask,
    *,
    handlers: dict[str, TaskHandler] | None = None,
) -> BackgroundTask:
    """Execute a claimed BackgroundTask with exponential backoff and DLQ handling."""
    active_handlers = handlers or DEFAULT_TASK_HANDLERS
    handler = active_handlers.get(task.task_type)
    now = utc_now()

    try:
        if handler is None:
            raise ValueError(f"Unknown task_type: {task.task_type}")
        result = handler(db, task)
        task.status = "completed"
        task.result = result
        task.completed_at = now
        task.last_error = None
        task.locked_by = None
        task.locked_at = None
        db.commit()
        db.refresh(task)
        return task
    except Exception as exc:
        db.rollback()
        refreshed = db.scalar(select(BackgroundTask).where(BackgroundTask.id == task.id))
        if refreshed is None:
            raise
        refreshed.locked_by = None
        refreshed.locked_at = None
        refreshed.last_error = str(exc)

        if refreshed.attempts < refreshed.max_attempts:
            backoff_seconds = min(300, 5 * (2 ** max(0, refreshed.attempts - 1)))
            refreshed.status = "retry_scheduled"
            refreshed.run_after = now + timedelta(seconds=backoff_seconds)
        else:
            refreshed.status = "dead_letter"
            if refreshed.user_id:
                create_notification(
                    db,
                    user_id=refreshed.user_id,
                    kind="task_failed",
                    title=f"Task moved to dead-letter: {refreshed.task_type}",
                    message=str(exc),
                    resource_type="background_task",
                    resource_id=refreshed.id,
                )
        db.commit()
        db.refresh(refreshed)
        return refreshed


def enqueue_due_schedules(db: Session) -> int:
    """Inspect enabled AutomationSchedules and enqueue tasks that are due."""
    now = utc_now()
    due_schedules = list(
        db.scalars(
            select(AutomationSchedule).where(
                AutomationSchedule.enabled.is_(True),
                AutomationSchedule.next_run_at <= now,
            )
        ).all()
    )
    enqueued = 0
    for sched in due_schedules:
        prefs = get_or_create_preferences(db, sched.user_id)
        sched.last_run_at = now
        sched.next_run_at = now + timedelta(minutes=sched.interval_minutes)
        if prefs.automation_paused:
            continue

        key = f"sched-{sched.id}-{int(now.timestamp() // 60)}"
        _, created = enqueue_task(
            db,
            user_id=sched.user_id,
            payload=BackgroundTaskCreateRequest(
                task_type=sched.task_type,  # type: ignore[arg-type]
                payload=sched.payload,
                idempotency_key=key,
            ),
        )
        if created:
            enqueued += 1

    db.commit()
    return enqueued


def run_worker_cycle(
    db: Session,
    *,
    worker_id: str,
    max_tasks: int = 10,
    handlers: dict[str, TaskHandler] | None = None,
) -> int:
    """Run one persistent worker cycle: recover stale locks, enqueue schedules, process due tasks."""
    recover_stale_tasks(db)
    enqueue_due_schedules(db)

    processed = 0
    for _ in range(max_tasks):
        task = claim_next_task(db, worker_id=worker_id)
        if task is None:
            break
        record_worker_heartbeat(db, worker_id=worker_id, current_task_id=task.id)
        process_task(db, task, handlers=handlers)
        processed += 1

    record_worker_heartbeat(
        db,
        worker_id=worker_id,
        current_task_id=None,
        processed_increment=processed,
    )
    return processed


def create_schedule(
    db: Session,
    *,
    user_id: str,
    payload: AutomationScheduleCreateRequest,
) -> AutomationSchedule:
    sched = AutomationSchedule(
        user_id=user_id,
        name=payload.name.strip(),
        task_type=payload.task_type,
        payload=payload.payload,
        interval_minutes=payload.interval_minutes,
        enabled=payload.enabled,
        next_run_at=utc_now(),
    )
    db.add(sched)
    db.commit()
    db.refresh(sched)
    return sched


def get_automation_status(db: Session, user_id: str) -> AutomationStatusResponse:
    prefs = get_or_create_preferences(db, user_id)

    def _count(st: str) -> int:
        return (
            db.scalar(
                select(func.count(BackgroundTask.id)).where(
                    BackgroundTask.user_id == user_id,
                    BackgroundTask.status == st,
                )
            )
            or 0
        )

    workers = list(db.scalars(select(WorkerHeartbeat)).all())
    return AutomationStatusResponse(
        automation_mode=prefs.automation_mode,
        automation_paused=prefs.automation_paused,
        autonomous_enabled=prefs.autonomous_enabled,
        queued_tasks=_count("queued") + _count("retry_scheduled"),
        running_tasks=_count("running"),
        dead_letter_tasks=_count("dead_letter"),
        completed_tasks=_count("completed"),
        unread_notifications=count_unread_notifications(db, user_id),
        workers=workers,  # type: ignore[arg-type]
    )
