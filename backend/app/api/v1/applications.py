from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.application import Application
from app.models.user import User
from app.schemas.application import (
    ApplicationAttemptResponse,
    ApplicationDetailResponse,
    ApplicationPrepareRequest,
    ApplicationResponse,
    ApplicationStatusHistoryResponse,
    ApplicationStatusUpdateRequest,
    ApplicationSubmitRequest,
    DashboardStatsResponse,
)
from app.services.application_service import (
    ApplicationNotFoundError,
    ApplicationRuleError,
    compute_elapsed_days,
    get_application_detail,
    get_dashboard_stats,
    list_applications,
    prepare_application,
    submit_application,
    transition_application_status,
)

router = APIRouter(prefix="/applications", tags=["applications"])


def _serialize_application(app_record: Application) -> ApplicationResponse:
    data = ApplicationResponse.model_validate(app_record).model_dump()
    data["elapsed_days"] = compute_elapsed_days(app_record.applied_at)
    return ApplicationResponse(**data)


@router.get("/stats", response_model=DashboardStatsResponse)
def read_dashboard_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardStatsResponse:
    """Return summary counts for jobs, pending reviews, and application statuses."""
    return get_dashboard_stats(db, current_user.id)


@router.get("", response_model=list[ApplicationResponse])
def read_applications(
    q: str | None = Query(default=None),
    status_filter: str | None = Query(default=None, alias="status"),
    method: str | None = Query(default=None),
    sort_by: str = Query(default="last_activity_at"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ApplicationResponse]:
    """List tracked applications with search, filtering, and sorting."""
    apps = list_applications(
        db,
        user_id=current_user.id,
        query=q,
        status_filter=status_filter,
        method_filter=method,
        sort_by=sort_by,
    )
    return [_serialize_application(a) for a in apps]


@router.post("/prepare", response_model=ApplicationResponse, status_code=status.HTTP_201_CREATED)
def prepare(
    payload: ApplicationPrepareRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    """Prepare an application packet for an eligible opportunity."""
    try:
        app_record = prepare_application(db, user=current_user, payload=payload)
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApplicationRuleError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _serialize_application(app_record)


@router.get("/{application_id}", response_model=ApplicationDetailResponse)
def read_application_detail(
    application_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationDetailResponse:
    """Retrieve application details along with attempt logs and status history."""
    try:
        app_record, attempts, history = get_application_detail(
            db,
            user_id=current_user.id,
            application_id=application_id,
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    base = _serialize_application(app_record).model_dump()
    base["attempts"] = [ApplicationAttemptResponse.model_validate(a) for a in attempts]
    base["history"] = [ApplicationStatusHistoryResponse.model_validate(h) for h in history]
    return ApplicationDetailResponse(**base)


@router.post("/{application_id}/submit", response_model=ApplicationResponse)
def submit(
    application_id: str,
    payload: ApplicationSubmitRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    """Idempotently record submission evidence or failure for an application."""
    try:
        app_record = submit_application(
            db,
            user_id=current_user.id,
            application_id=application_id,
            payload=payload,
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApplicationRuleError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _serialize_application(app_record)


@router.post("/{application_id}/status", response_model=ApplicationResponse)
def update_status(
    application_id: str,
    payload: ApplicationStatusUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    """Transition an application status with explicit confidence tracking."""
    try:
        app_record = transition_application_status(
            db,
            user_id=current_user.id,
            application_id=application_id,
            payload=payload,
        )
    except ApplicationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ApplicationRuleError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _serialize_application(app_record)
