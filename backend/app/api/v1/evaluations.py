from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.evaluation import JobMatch, VerificationEvidence
from app.models.job import JobListing
from app.models.user import User
from app.schemas.evaluation import (
    BatchEvaluateResponse,
    JobEvaluationResponse,
    JobMatchResponse,
    ReviewDecisionRequest,
    ReviewQueueItemResponse,
    VerificationEvidenceResponse,
)
from app.schemas.jobs import JobListingResponse
from app.services.job_discovery_service import JobNotFoundError, get_job_detail_for_user
from app.services.matching_service import decide_pending_review, evaluate_job_for_user

router = APIRouter(tags=["evaluation"])


@router.post("/jobs/evaluate-pending", response_model=BatchEvaluateResponse)
def evaluate_pending_jobs(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BatchEvaluateResponse:
    """Evaluate all newly discovered jobs against profile, preferences, and credibility."""
    jobs = list(
        db.scalars(
            select(JobListing).where(
                JobListing.user_id == current_user.id,
                JobListing.processing_status == "discovered",
            )
        ).all()
    )
    eligible_count = 0
    pending_count = 0
    ineligible_count = 0

    for job in jobs:
        evaluate_job_for_user(db, user_id=current_user.id, job=job)
        if job.processing_status == "eligible":
            eligible_count += 1
        elif job.processing_status == "pending_review":
            pending_count += 1
        else:
            ineligible_count += 1

    return BatchEvaluateResponse(
        evaluated_count=len(jobs),
        eligible_count=eligible_count,
        pending_review_count=pending_count,
        ineligible_count=ineligible_count,
    )


@router.post("/jobs/{job_id}/evaluate", response_model=JobEvaluationResponse)
def evaluate_single_job(
    job_id: str,
    resume_id: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobEvaluationResponse:
    """Run credibility verification, deterministic eligibility, and resume matching on a job."""
    try:
        job, _ = get_job_detail_for_user(db, user_id=current_user.id, job_id=job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    match, evidence = evaluate_job_for_user(
        db,
        user_id=current_user.id,
        job=job,
        resume_id=resume_id,
    )
    return JobEvaluationResponse(
        job=JobListingResponse.model_validate(job),
        match=JobMatchResponse.model_validate(match),
        verification_evidence=[VerificationEvidenceResponse.model_validate(e) for e in evidence],
    )


@router.get("/jobs/{job_id}/evaluation", response_model=JobEvaluationResponse)
def read_job_evaluation(
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobEvaluationResponse:
    """Retrieve stored match analysis and verification evidence for a job."""
    try:
        job, _ = get_job_detail_for_user(db, user_id=current_user.id, job_id=job_id)
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    match = db.scalar(
        select(JobMatch).where(
            JobMatch.user_id == current_user.id,
            JobMatch.job_listing_id == job.id,
        )
    )
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Job has not been evaluated yet.",
        )

    evidence = list(
        db.scalars(
            select(VerificationEvidence).where(
                VerificationEvidence.user_id == current_user.id,
                VerificationEvidence.job_listing_id == job.id,
            )
        ).all()
    )
    return JobEvaluationResponse(
        job=JobListingResponse.model_validate(job),
        match=JobMatchResponse.model_validate(match),
        verification_evidence=[VerificationEvidenceResponse.model_validate(e) for e in evidence],
    )


@router.get("/review-queue", response_model=list[ReviewQueueItemResponse])
def read_review_queue(
    include_eligible: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReviewQueueItemResponse]:
    """Return opportunities requiring user review (with match & verification evidence)."""
    statuses = ["pending_review", "eligible"] if include_eligible else ["pending_review"]
    jobs = list(
        db.scalars(
            select(JobListing)
            .where(
                JobListing.user_id == current_user.id,
                JobListing.processing_status.in_(statuses),
            )
            .order_by(JobListing.discovered_at.desc())
        ).all()
    )

    items: list[ReviewQueueItemResponse] = []
    for job in jobs:
        match = db.scalar(
            select(JobMatch).where(
                JobMatch.user_id == current_user.id,
                JobMatch.job_listing_id == job.id,
            )
        )
        evidence = list(
            db.scalars(
                select(VerificationEvidence).where(
                    VerificationEvidence.user_id == current_user.id,
                    VerificationEvidence.job_listing_id == job.id,
                )
            ).all()
        )
        items.append(
            ReviewQueueItemResponse(
                job=JobListingResponse.model_validate(job),
                match=JobMatchResponse.model_validate(match) if match else None,
                verification_evidence=[
                    VerificationEvidenceResponse.model_validate(e) for e in evidence
                ],
            )
        )
    return items


@router.post("/review-queue/{job_id}/decision", response_model=JobMatchResponse)
def submit_review_decision(
    job_id: str,
    payload: ReviewDecisionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> JobMatchResponse:
    """Approve or reject a pending-review opportunity."""
    try:
        job, _ = get_job_detail_for_user(db, user_id=current_user.id, job_id=job_id)
        match = decide_pending_review(
            db,
            user_id=current_user.id,
            job=job,
            decision=payload.decision,
            notes=payload.notes,
        )
    except JobNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return JobMatchResponse.model_validate(match)
