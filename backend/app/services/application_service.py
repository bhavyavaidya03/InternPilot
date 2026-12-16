from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.base import utc_now
from app.models.application import (
    Application,
    ApplicationAttempt,
    ApplicationStatusHistory,
)
from app.models.company import RecruiterContact
from app.models.evaluation import JobMatch
from app.models.job import JobListing
from app.models.resume import Resume
from app.models.user import User
from app.schemas.application import (
    ApplicationPrepareRequest,
    ApplicationStatusUpdateRequest,
    ApplicationSubmitRequest,
    DashboardStatsResponse,
)
from app.services.audit_service import record_audit_event
from app.services.followup_service import cancel_active_followups_for_application
from app.services.profile_service import get_or_create_preferences, get_or_create_profile

ALLOWED_STATUS_TRANSITIONS: dict[str, set[str]] = {
    "application_prepared": {
        "awaiting_approval",
        "submission_failed",
        "withdrawn",
        "closed_or_expired",
    },
    "awaiting_approval": {
        "submission_failed",
        "withdrawn",
        "closed_or_expired",
    },
    "submission_failed": {
        "application_prepared",
        "awaiting_approval",
        "withdrawn",
        "closed_or_expired",
    },
    "submitted": {
        "under_review",
        "assessment_or_interview",
        "offer_received",
        "rejected",
        "withdrawn",
        "closed_or_expired",
    },
    "under_review": {
        "assessment_or_interview",
        "offer_received",
        "rejected",
        "withdrawn",
        "closed_or_expired",
    },
    "assessment_or_interview": {
        "offer_received",
        "rejected",
        "withdrawn",
        "closed_or_expired",
    },
    "offer_received": {"rejected", "withdrawn"},
    "rejected": set(),
    "withdrawn": set(),
    "closed_or_expired": set(),
}


class ApplicationNotFoundError(ValueError):
    """Raised when an application does not exist for the authenticated user."""


class ApplicationRuleError(ValueError):
    """Raised when an application operation violates eligibility, evidence, or state rules."""


def compute_elapsed_days(applied_at: datetime | None) -> int | None:
    if applied_at is None:
        return None
    ref = applied_at.replace(tzinfo=UTC) if applied_at.tzinfo is None else applied_at
    return max(0, (utc_now() - ref).days)


def _record_history(
    db: Session,
    *,
    user_id: str,
    application_id: str,
    from_status: str | None,
    to_status: str,
    confidence: str,
    reason: str | None,
    changed_by: str = "user",
) -> None:
    db.add(
        ApplicationStatusHistory(
            user_id=user_id,
            application_id=application_id,
            from_status=from_status,
            to_status=to_status,
            confidence=confidence,
            reason=reason,
            changed_by=changed_by,
        )
    )


def prepare_application(
    db: Session,
    *,
    user: User,
    payload: ApplicationPrepareRequest,
) -> Application:
    """Create or update a prepared application packet using verified profile & resume data."""
    job = db.scalar(
        select(JobListing).where(
            JobListing.id == payload.job_listing_id,
            JobListing.user_id == user.id,
        )
    )
    if job is None:
        raise ApplicationNotFoundError("Job listing not found")

    if job.freshness_status in {"expired", "closed", "unavailable"}:
        raise ApplicationRuleError(
            f"Cannot prepare application: listing freshness is '{job.freshness_status}'."
        )

    if job.verification_status == "high_risk":
        raise ApplicationRuleError(
            "Cannot prepare application for a high-risk listing."
        )

    match = db.scalar(
        select(JobMatch).where(
            JobMatch.user_id == user.id,
            JobMatch.job_listing_id == job.id,
        )
    )
    if match is not None and not match.eligibility_passed:
        raise ApplicationRuleError(
            "Cannot prepare application: listing failed mandatory eligibility or exclusion rules."
        )

    profile = get_or_create_profile(db, user.id)
    preferences = get_or_create_preferences(db, user.id)

    resume: Resume | None = None
    if payload.resume_id:
        resume = db.scalar(
            select(Resume).where(Resume.id == payload.resume_id, Resume.user_id == user.id)
        )
        if resume is None:
            raise ApplicationNotFoundError("Selected resume not found")
    else:
        resume = db.scalar(
            select(Resume)
            .where(Resume.user_id == user.id)
            .order_by(Resume.is_primary.desc(), Resume.version.desc())
        )

    contact: RecruiterContact | None = None
    if payload.recruiter_contact_id:
        contact = db.scalar(
            select(RecruiterContact).where(
                RecruiterContact.id == payload.recruiter_contact_id,
                RecruiterContact.user_id == user.id,
            )
        )
    else:
        contact = db.scalar(
            select(RecruiterContact)
            .where(
                RecruiterContact.user_id == user.id,
                RecruiterContact.company_id == job.company_id,
                RecruiterContact.email.is_not(None),
            )
            .order_by(RecruiterContact.verification_status.asc())
        )

    method = payload.application_method or job.application_method
    if method == "email" and contact is None:
        method = "company_portal" if job.application_url else "manual"

    mapped_fields = {
        "full_name": user.full_name,
        "email": user.email,
        "phone": profile.phone,
        "location": profile.location,
        "linkedin_url": profile.linkedin_url,
        "github_url": profile.github_url,
        "portfolio_url": profile.portfolio_url,
        "highest_degree": profile.highest_degree,
        "institution": profile.institution,
        "graduation_year": profile.graduation_year,
        "work_authorization": profile.work_authorization,
        "skills": profile.skills,
        "custom_answers": payload.custom_answers,
    }

    missing_fields: list[str] = []
    if resume is None:
        missing_fields.append("resume")
    if method == "email" and (contact is None or not contact.email):
        missing_fields.append("recruiter_email")
    if method in {"company_portal", "api_integration"} and not (
        job.application_url or job.original_url
    ):
        missing_fields.append("application_url")

    prepared_payload = {
        "mapped_fields": mapped_fields,
        "missing_fields": missing_fields,
        "resume_label": resume.label if resume else None,
        "resume_version": resume.version if resume else None,
        "recipient_email": contact.email if contact else None,
    }

    now = utc_now()
    existing = db.scalar(
        select(Application).where(
            Application.user_id == user.id,
            Application.job_listing_id == job.id,
        )
    )

    if existing is not None:
        if existing.status == "submitted":
            raise ApplicationRuleError(
                "An application for this opportunity has already been submitted."
            )
        prev_status = existing.status
        existing.resume_id = resume.id if resume else None
        existing.recruiter_contact_id = contact.id if contact else None
        existing.application_method = method
        existing.match_score_snapshot = match.match_score if match else None
        if payload.notes is not None:
            existing.notes = payload.notes
        existing.prepared_payload = prepared_payload
        existing.last_activity_at = now
        next_status = (
            "application_prepared"
            if missing_fields
            else ("awaiting_approval" if preferences.require_approval_before_send else "application_prepared")
        )
        existing.status = next_status
        existing.status_confidence = "system"
        existing.next_action = (
            f"Provide missing fields: {', '.join(missing_fields)}"
            if missing_fields
            else "Review packet and confirm submission"
        )
        if prev_status != next_status:
            _record_history(
                db,
                user_id=user.id,
                application_id=existing.id,
                from_status=prev_status,
                to_status=next_status,
                confidence="system",
                reason="Application packet refreshed",
                changed_by="system",
            )
        app_record = existing
    else:
        initial_status = (
            "application_prepared"
            if missing_fields
            else ("awaiting_approval" if preferences.require_approval_before_send else "application_prepared")
        )
        app_record = Application(
            user_id=user.id,
            job_listing_id=job.id,
            resume_id=resume.id if resume else None,
            recruiter_contact_id=contact.id if contact else None,
            company_name=job.company_name,
            job_title=job.title,
            source_platform=job.source_platform,
            original_url=job.original_url,
            application_url=job.application_url,
            application_method=method,
            match_score_snapshot=match.match_score if match else None,
            notes=payload.notes,
            status=initial_status,
            status_confidence="system",
            last_activity_at=now,
            next_action=(
                f"Provide missing fields: {', '.join(missing_fields)}"
                if missing_fields
                else "Review packet and confirm submission"
            ),
            prepared_payload=prepared_payload,
        )
        db.add(app_record)
        db.flush()
        _record_history(
            db,
            user_id=user.id,
            application_id=app_record.id,
            from_status=None,
            to_status=initial_status,
            confidence="system",
            reason="Prepared application packet",
            changed_by="system",
        )

    record_audit_event(
        db,
        user_id=user.id,
        action="application.prepare",
        resource_type="application",
        resource_id=app_record.id,
        details={
            "job_listing_id": job.id,
            "method": method,
            "missing_fields": missing_fields,
            "status": app_record.status,
        },
    )
    db.commit()
    db.refresh(app_record)
    return app_record


def submit_application(
    db: Session,
    *,
    user_id: str,
    application_id: str,
    payload: ApplicationSubmitRequest,
) -> Application:
    """Record or confirm an application submission idempotently with required evidence."""
    app_record = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == user_id,
        )
    )
    if app_record is None:
        raise ApplicationNotFoundError("Application not found")

    # Idempotency check: same idempotency_key returns without creating a duplicate attempt
    existing_attempt = db.scalar(
        select(ApplicationAttempt).where(
            ApplicationAttempt.idempotency_key == payload.idempotency_key,
            ApplicationAttempt.user_id == user_id,
        )
    )
    if existing_attempt is not None:
        return app_record

    if app_record.status == "submitted":
        raise ApplicationRuleError("Duplicate submission prevented: application is already submitted.")

    missing = app_record.prepared_payload.get("missing_fields") or []
    if payload.outcome == "submitted" and missing:
        raise ApplicationRuleError(
            f"Cannot submit application while mandatory fields are missing: {', '.join(missing)}"
        )

    if payload.outcome == "submitted" and not (
        payload.confirmation_id or payload.evidence or payload.manual_confirmed
    ):
        raise ApplicationRuleError(
            "Submission requires credible evidence (confirmation_id/evidence) or explicit manual confirmation."
        )

    attempt_count = (
        db.scalar(
            select(func.count(ApplicationAttempt.id)).where(
                ApplicationAttempt.application_id == app_record.id
            )
        )
        or 0
    )

    now = utc_now()
    attempt = ApplicationAttempt(
        user_id=user_id,
        application_id=app_record.id,
        idempotency_key=payload.idempotency_key,
        attempt_number=attempt_count + 1,
        method=app_record.application_method,
        outcome=payload.outcome,
        confirmation_id=payload.confirmation_id,
        error_message=payload.error_message,
        evidence=payload.evidence,
        attempted_at=now,
    )
    db.add(attempt)

    prev_status = app_record.status
    if payload.outcome == "submitted":
        confidence = "confirmed" if (payload.confirmation_id or payload.evidence) else "user_reported"
        app_record.status = "submitted"
        app_record.status_confidence = confidence
        app_record.applied_at = now
        app_record.last_activity_at = now
        app_record.follow_up_eligible = True
        app_record.follow_up_due_at = now + timedelta(days=7)
        app_record.next_action = "Wait for response; follow up in 7 days if no reply"
        app_record.submission_confirmation_id = payload.confirmation_id
        app_record.submission_evidence = payload.evidence or {
            "manual_confirmed": payload.manual_confirmed
        }

        job = db.scalar(select(JobListing).where(JobListing.id == app_record.job_listing_id))
        if job is not None:
            job.processing_status = "applied"

        _record_history(
            db,
            user_id=user_id,
            application_id=app_record.id,
            from_status=prev_status,
            to_status="submitted",
            confidence=confidence,
            reason=(
                f"Submitted with confirmation {payload.confirmation_id}"
                if payload.confirmation_id
                else "Submitted and confirmed by user"
            ),
            changed_by="user" if payload.manual_confirmed else "system",
        )
    else:
        app_record.status = "submission_failed"
        app_record.status_confidence = "confirmed"
        app_record.last_activity_at = now
        app_record.next_action = "Inspect failure details and retry safely"
        _record_history(
            db,
            user_id=user_id,
            application_id=app_record.id,
            from_status=prev_status,
            to_status="submission_failed",
            confidence="confirmed",
            reason=payload.error_message or "Submission attempt failed",
            changed_by="system",
        )

    record_audit_event(
        db,
        user_id=user_id,
        action=f"application.{payload.outcome}",
        resource_type="application",
        resource_id=app_record.id,
        outcome="success" if payload.outcome == "submitted" else "failure",
        details={
            "attempt_number": attempt.attempt_number,
            "confirmation_id": payload.confirmation_id,
            "error_message": payload.error_message,
        },
    )
    db.commit()
    db.refresh(app_record)
    return app_record


def transition_application_status(
    db: Session,
    *,
    user_id: str,
    application_id: str,
    payload: ApplicationStatusUpdateRequest,
) -> Application:
    """Apply a validated application status transition with honest confidence labeling."""
    app_record = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == user_id,
        )
    )
    if app_record is None:
        raise ApplicationNotFoundError("Application not found")

    if payload.status == "submitted":
        raise ApplicationRuleError(
            "Use the /submit endpoint with confirmation evidence to transition to 'submitted'."
        )

    allowed = ALLOWED_STATUS_TRANSITIONS.get(app_record.status, set())
    if payload.status not in allowed:
        raise ApplicationRuleError(
            f"Invalid status transition from '{app_record.status}' to '{payload.status}'."
        )

    prev_status = app_record.status
    now = utc_now()
    app_record.status = payload.status
    app_record.status_confidence = payload.confidence
    app_record.last_activity_at = now

    if payload.status in {"rejected", "withdrawn", "closed_or_expired", "offer_received"}:
        app_record.follow_up_eligible = False
        app_record.follow_up_due_at = None
        app_record.next_action = f"Closed ({payload.status.replace('_', ' ')})"
        cancel_active_followups_for_application(
            db,
            application_id=app_record.id,
            reason=f"Application moved to {payload.status}",
        )
    elif payload.status == "assessment_or_interview":
        app_record.follow_up_eligible = False
        app_record.next_action = "Prepare for assessment / interview"
        cancel_active_followups_for_application(
            db,
            application_id=app_record.id,
            reason="Assessment or interview scheduled",
        )
    elif payload.status == "under_review":
        app_record.next_action = "Monitor for interview invitation"
        cancel_active_followups_for_application(
            db,
            application_id=app_record.id,
            reason="Application moved to under_review",
        )

    _record_history(
        db,
        user_id=user_id,
        application_id=app_record.id,
        from_status=prev_status,
        to_status=payload.status,
        confidence=payload.confidence,
        reason=payload.reason,
        changed_by="user",
    )
    record_audit_event(
        db,
        user_id=user_id,
        action="application.status_change",
        resource_type="application",
        resource_id=app_record.id,
        details={
            "from_status": prev_status,
            "to_status": payload.status,
            "confidence": payload.confidence,
        },
    )
    db.commit()
    db.refresh(app_record)
    return app_record


def list_applications(
    db: Session,
    *,
    user_id: str,
    query: str | None = None,
    status_filter: str | None = None,
    method_filter: str | None = None,
    sort_by: str = "last_activity_at",
) -> list[Application]:
    stmt = select(Application).where(Application.user_id == user_id)
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            Application.company_name.ilike(pattern) | Application.job_title.ilike(pattern)
        )
    if status_filter:
        stmt = stmt.where(Application.status == status_filter)
    if method_filter:
        stmt = stmt.where(Application.application_method == method_filter)

    if sort_by == "match_score":
        stmt = stmt.order_by(Application.match_score_snapshot.desc())
    elif sort_by == "applied_at":
        stmt = stmt.order_by(Application.applied_at.desc())
    else:
        stmt = stmt.order_by(Application.last_activity_at.desc())

    return list(db.scalars(stmt).all())


def get_application_detail(
    db: Session,
    *,
    user_id: str,
    application_id: str,
) -> tuple[Application, list[ApplicationAttempt], list[ApplicationStatusHistory]]:
    app_record = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == user_id,
        )
    )
    if app_record is None:
        raise ApplicationNotFoundError("Application not found")

    attempts = list(
        db.scalars(
            select(ApplicationAttempt)
            .where(
                ApplicationAttempt.application_id == app_record.id,
                ApplicationAttempt.user_id == user_id,
            )
            .order_by(ApplicationAttempt.attempt_number.desc())
        ).all()
    )
    history = list(
        db.scalars(
            select(ApplicationStatusHistory)
            .where(
                ApplicationStatusHistory.application_id == app_record.id,
                ApplicationStatusHistory.user_id == user_id,
            )
            .order_by(ApplicationStatusHistory.changed_at.desc())
        ).all()
    )
    return app_record, attempts, history


def get_dashboard_stats(db: Session, user_id: str) -> DashboardStatsResponse:
    total_jobs = (
        db.scalar(select(func.count(JobListing.id)).where(JobListing.user_id == user_id)) or 0
    )
    pending_reviews = (
        db.scalar(
            select(func.count(JobListing.id)).where(
                JobListing.user_id == user_id,
                JobListing.processing_status == "pending_review",
            )
        )
        or 0
    )
    eligible_jobs = (
        db.scalar(
            select(func.count(JobListing.id)).where(
                JobListing.user_id == user_id,
                JobListing.processing_status == "eligible",
            )
        )
        or 0
    )

    apps = list(db.scalars(select(Application).where(Application.user_id == user_id)).all())
    return DashboardStatsResponse(
        total_jobs_discovered=total_jobs,
        pending_reviews=pending_reviews,
        eligible_jobs=eligible_jobs,
        total_applications=len(apps),
        awaiting_approval=sum(1 for a in apps if a.status == "awaiting_approval"),
        submitted=sum(1 for a in apps if a.status == "submitted"),
        failed_submissions=sum(1 for a in apps if a.status == "submission_failed"),
        interviews=sum(1 for a in apps if a.status == "assessment_or_interview"),
        offers=sum(1 for a in apps if a.status == "offer_received"),
        rejections=sum(1 for a in apps if a.status == "rejected"),
        upcoming_follow_ups=sum(1 for a in apps if a.follow_up_eligible),
    )
