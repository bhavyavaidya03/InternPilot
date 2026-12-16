import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.jobs import (
    ConnectorDiscoveryRequest,
    ConnectorDiscoveryResponse,
    JobListingDetailResponse,
    JobListingResponse,
    JobSourceResponse,
    ManualJobImportRequest,
)
from app.services.job_discovery_service import (
    JobNotFoundError,
    get_job_detail_for_user,
    import_manual_job,
    list_jobs,
    refresh_job_freshness,
    run_connector_discovery,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[JobListingResponse])
def read_jobs(
    q: str | None = Query(default=None),
    work_mode: str | None = Query(default=None),
    employment_type: str | None = Query(default=None),
    freshness_status: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[JobListingResponse]:
    """List discovered and imported job opportunities for the authenticated user."""
    jobs = list_jobs(
        db,
        user_id=current_user.id,
        query=q,
        work_mode=work_mode,
        employment_type=employment_type,
        freshness_status=freshness_status,
    )
    return [JobListingResponse.model_validate(j) for j in jobs]


@router.get("/{job_id}", response_model=JobListingDetailResponse)
def read_job_detail(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobListingDetailResponse:
    """Get full job details including all deduplicated source records."""
    try:
        job, sources = get_job_detail_for_user(db, user_id=current_user.id, job_id=job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    data = JobListingResponse.model_validate(job).model_dump()
    data["sources"] = [JobSourceResponse.model_validate(s) for s in sources]
    return JobListingDetailResponse(**data)


@router.post("/import", response_model=JobListingResponse, status_code=status.HTTP_201_CREATED)
def import_job(
    payload: ManualJobImportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobListingResponse:
    """Import a job manually or from a permitted URL with automatic deduplication."""
    job, _ = import_manual_job(db, user_id=current_user.id, payload=payload)
    return JobListingResponse.model_validate(job)


@router.post("/discover", response_model=ConnectorDiscoveryResponse)
def discover_jobs(
    payload: ConnectorDiscoveryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConnectorDiscoveryResponse:
    """Run a permitted discovery connector (Greenhouse, Lever, or Remotive)."""
    try:
        fetched, created, dedup, jobs = run_connector_discovery(
            db,
            user_id=current_user.id,
            payload=payload,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"External job source request failed: {exc}",
        ) from exc

    return ConnectorDiscoveryResponse(
        connector=payload.connector,
        fetched_count=fetched,
        created_count=created,
        deduplicated_count=dedup,
        jobs=[JobListingResponse.model_validate(j) for j in jobs],
    )


@router.post("/{job_id}/check-freshness", response_model=JobListingResponse)
def check_freshness(
    job_id: str,
    check_remote_url: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobListingResponse:
    """Check whether a job listing is still active, expired, closed, or unavailable."""
    try:
        job = refresh_job_freshness(
            db,
            user_id=current_user.id,
            job_id=job_id,
            check_remote_url=check_remote_url,
        )
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return JobListingResponse.model_validate(job)
