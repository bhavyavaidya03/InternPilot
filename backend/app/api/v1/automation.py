from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.automation import AutomationSchedule, BackgroundTask
from app.models.user import User
from app.schemas.automation import (
    AutomationScheduleCreateRequest,
    AutomationScheduleResponse,
    AutomationStatusResponse,
    BackgroundTaskCreateRequest,
    BackgroundTaskResponse,
    NotificationResponse,
)
from app.services.audit_service import record_audit_event
from app.services.automation_service import (
    create_schedule,
    enqueue_task,
    get_automation_status,
    retry_dead_letter_task,
    run_worker_cycle,
)
from app.services.notification_service import (
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
)
from app.services.profile_service import get_or_create_preferences

router = APIRouter(tags=["automation"])


@router.get("/automation/status", response_model=AutomationStatusResponse)
def read_automation_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationStatusResponse:
    """Return automation mode, pause state, queue metrics, and worker heartbeats."""
    return get_automation_status(db, current_user.id)


@router.post("/automation/pause", response_model=AutomationStatusResponse)
def pause_automation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationStatusResponse:
    """Pause background automation immediately for the authenticated user."""
    prefs = get_or_create_preferences(db, current_user.id)
    prefs.automation_paused = True
    record_audit_event(db, user_id=current_user.id, action="automation.pause")
    db.commit()
    return get_automation_status(db, current_user.id)


@router.post("/automation/resume", response_model=AutomationStatusResponse)
def resume_automation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationStatusResponse:
    """Resume background automation for the authenticated user."""
    prefs = get_or_create_preferences(db, current_user.id)
    prefs.automation_paused = False
    record_audit_event(db, user_id=current_user.id, action="automation.resume")
    db.commit()
    return get_automation_status(db, current_user.id)


@router.get("/automation/tasks", response_model=list[BackgroundTaskResponse])
def read_tasks(
    status_filter: str | None = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BackgroundTaskResponse]:
    """List background tasks queued or executed for the authenticated user."""
    stmt = (
        select(BackgroundTask)
        .where(BackgroundTask.user_id == current_user.id)
        .order_by(BackgroundTask.created_at.desc())
        .limit(50)
    )
    if status_filter:
        stmt = stmt.where(BackgroundTask.status == status_filter)
    return [BackgroundTaskResponse.model_validate(t) for t in db.scalars(stmt).all()]


@router.post(
    "/automation/tasks",
    response_model=BackgroundTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
def enqueue_background_task(
    payload: BackgroundTaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundTaskResponse:
    """Enqueue a persistent background task."""
    task, _ = enqueue_task(db, user_id=current_user.id, payload=payload)
    return BackgroundTaskResponse.model_validate(task)


@router.post("/automation/tasks/{task_id}/retry", response_model=BackgroundTaskResponse)
def retry_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BackgroundTaskResponse:
    """Re-queue a dead-lettered background task."""
    try:
        task = retry_dead_letter_task(db, user_id=current_user.id, task_id=task_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return BackgroundTaskResponse.model_validate(task)


@router.post("/automation/run-cycle")
def trigger_worker_cycle(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    """Run one immediate worker cycle (useful when running without the standalone daemon)."""
    _ = current_user
    processed = run_worker_cycle(db, worker_id="api-on-demand")
    return {"processed_count": processed}


@router.get("/automation/schedules", response_model=list[AutomationScheduleResponse])
def read_schedules(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AutomationScheduleResponse]:
    stmt = (
        select(AutomationSchedule)
        .where(AutomationSchedule.user_id == current_user.id)
        .order_by(AutomationSchedule.created_at.desc())
    )
    return [AutomationScheduleResponse.model_validate(s) for s in db.scalars(stmt).all()]


@router.post(
    "/automation/schedules",
    response_model=AutomationScheduleResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_schedule(
    payload: AutomationScheduleCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AutomationScheduleResponse:
    sched = create_schedule(db, user_id=current_user.id, payload=payload)
    return AutomationScheduleResponse.model_validate(sched)


@router.delete("/automation/schedules/{schedule_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_schedule(
    schedule_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    sched = db.scalar(
        select(AutomationSchedule).where(
            AutomationSchedule.id == schedule_id,
            AutomationSchedule.user_id == current_user.id,
        )
    )
    if sched is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Schedule not found")
    db.delete(sched)
    db.commit()


@router.get("/notifications", response_model=list[NotificationResponse])
def read_notifications(
    unread_only: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[NotificationResponse]:
    items = list_notifications(db, user_id=current_user.id, unread_only=unread_only)
    return [NotificationResponse.model_validate(n) for n in items]


@router.post("/notifications/{notification_id}/read", response_model=NotificationResponse)
def mark_read(
    notification_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    try:
        notif = mark_notification_read(
            db, user_id=current_user.id, notification_id=notification_id
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return NotificationResponse.model_validate(notif)


@router.post("/notifications/read-all")
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    updated = mark_all_notifications_read(db, user_id=current_user.id)
    return {"marked_read": updated}
