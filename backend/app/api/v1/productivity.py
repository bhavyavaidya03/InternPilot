from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.productivity import (
    FocusSessionResponse,
    FocusSessionStartRequest,
    FocusSessionStopRequest,
    FollowUpResponse,
    FollowUpScheduleRequest,
    FollowUpSendRequest,
    ProductivitySummaryResponse,
    TaskCreateRequest,
    TaskResponse,
    TaskUpdateRequest,
)
from app.services.followup_service import (
    FollowUpRuleError,
    list_followups,
    process_due_followups,
    schedule_followup,
    send_followup,
)
from app.services.gmail_service import GmailIntegrationError
from app.services.productivity_service import (
    FocusRuleError,
    ProductivityNotFoundError,
    create_task,
    delete_task,
    generate_application_tasks,
    get_productivity_summary,
    list_focus_sessions,
    list_tasks_ordered,
    process_due_task_reminders,
    start_focus_session,
    stop_focus_session,
    update_task,
)

router = APIRouter(tags=["productivity"])


# --- Follow-Ups ---


@router.get("/follow-ups", response_model=list[FollowUpResponse])
def read_followups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FollowUpResponse]:
    return [FollowUpResponse.model_validate(f) for f in list_followups(db, current_user.id)]


@router.post("/follow-ups", response_model=FollowUpResponse, status_code=status.HTTP_201_CREATED)
def create_followup(
    payload: FollowUpScheduleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpResponse:
    try:
        fu = schedule_followup(
            db,
            user_id=current_user.id,
            application_id=payload.application_id,
            interval_days=payload.interval_days,
        )
    except FollowUpRuleError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return FollowUpResponse.model_validate(fu)


@router.post("/follow-ups/process-due")
def run_due_followups(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return process_due_followups(db, user_id=current_user.id)


@router.post("/follow-ups/{followup_id}/send", response_model=FollowUpResponse)
def approve_and_send_followup(
    followup_id: str,
    payload: FollowUpSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FollowUpResponse:
    try:
        fu = send_followup(
            db,
            user=current_user,
            followup_id=followup_id,
            user_approved_send=payload.user_approved_send,
            outcome_notes=payload.outcome_notes,
        )
    except (FollowUpRuleError, GmailIntegrationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return FollowUpResponse.model_validate(fu)


# --- Tasks ---


@router.get("/tasks", response_model=list[TaskResponse])
def read_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskResponse]:
    ordered = list_tasks_ordered(db, current_user.id)
    results: list[TaskResponse] = []
    for task, blocked in ordered:
        data = TaskResponse.model_validate(task).model_dump()
        data["is_blocked"] = blocked
        results.append(TaskResponse(**data))
    return results


@router.post("/tasks", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
def add_task(
    payload: TaskCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    task = create_task(db, user_id=current_user.id, payload=payload)
    return TaskResponse.model_validate(task)


@router.post("/tasks/generate-from-applications", response_model=list[TaskResponse])
def generate_tasks(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[TaskResponse]:
    tasks = generate_application_tasks(db, user_id=current_user.id)
    return [TaskResponse.model_validate(t) for t in tasks]


@router.post("/tasks/process-reminders")
def run_task_reminders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    sent = process_due_task_reminders(db, user_id=current_user.id)
    return {"reminders_sent": sent}


@router.patch("/tasks/{task_id}", response_model=TaskResponse)
def patch_task(
    task_id: str,
    payload: TaskUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TaskResponse:
    try:
        task = update_task(db, user_id=current_user.id, task_id=task_id, payload=payload)
    except ProductivityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return TaskResponse.model_validate(task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    try:
        delete_task(db, user_id=current_user.id, task_id=task_id)
    except ProductivityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


# --- Focus Mode & Summary ---


@router.get("/focus-sessions", response_model=list[FocusSessionResponse])
def read_focus_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FocusSessionResponse]:
    return [FocusSessionResponse.model_validate(s) for s in list_focus_sessions(db, current_user.id)]


@router.post(
    "/focus-sessions/start",
    response_model=FocusSessionResponse,
    status_code=status.HTTP_201_CREATED,
)
def begin_focus_session(
    payload: FocusSessionStartRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FocusSessionResponse:
    try:
        sess = start_focus_session(db, user_id=current_user.id, payload=payload)
    except FocusRuleError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return FocusSessionResponse.model_validate(sess)


@router.post("/focus-sessions/{session_id}/stop", response_model=FocusSessionResponse)
def end_focus_session(
    session_id: str,
    payload: FocusSessionStopRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FocusSessionResponse:
    try:
        sess = stop_focus_session(
            db, user_id=current_user.id, session_id=session_id, payload=payload
        )
    except ProductivityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except FocusRuleError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return FocusSessionResponse.model_validate(sess)


@router.get("/productivity/summary", response_model=ProductivitySummaryResponse)
def read_productivity_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProductivitySummaryResponse:
    return get_productivity_summary(db, current_user.id)
