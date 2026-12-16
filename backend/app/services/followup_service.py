from datetime import timedelta

import httpx
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.db.base import ensure_utc, utc_now
from app.models.application import Application
from app.models.email import EmailDraft
from app.models.productivity import FollowUp
from app.models.user import User
from app.schemas.email import EmailDraftGenerateRequest, EmailDraftSendRequest
from app.services.audit_service import record_audit_event
from app.services.notification_service import create_notification

STOP_FOLLOWUP_STATUSES = {
    "under_review",
    "assessment_or_interview",
    "offer_received",
    "rejected",
    "withdrawn",
    "closed_or_expired",
}


class FollowUpRuleError(ValueError):
    """Raised when follow-up scheduling or sending violates safety/state rules."""


def cancel_active_followups_for_application(
    db: Session,
    *,
    application_id: str,
    reason: str,
) -> int:
    """Stop any pending follow-ups when a response, interview, or terminal state occurs."""
    res = db.execute(
        update(FollowUp)
        .where(
            FollowUp.application_id == application_id,
            FollowUp.status.in_(["scheduled", "draft_ready"]),
        )
        .values(status="cancelled", cancel_reason=reason[:255])
    )
    return int(res.rowcount or 0)


def schedule_followup(
    db: Session,
    *,
    user_id: str,
    application_id: str,
    interval_days: int = 7,
) -> FollowUp:
    """Schedule a follow-up reminder for a submitted application without duplicating."""
    app_record = db.scalar(
        select(Application).where(
            Application.id == application_id,
            Application.user_id == user_id,
        )
    )
    if app_record is None:
        raise FollowUpRuleError("Application not found")

    if app_record.status in STOP_FOLLOWUP_STATUSES:
        raise FollowUpRuleError(
            f"Cannot schedule follow-up: application is already '{app_record.status}'."
        )
    if app_record.status != "submitted":
        raise FollowUpRuleError(
            "Follow-ups can only be scheduled for submitted applications."
        )

    existing_active = db.scalar(
        select(FollowUp).where(
            FollowUp.application_id == application_id,
            FollowUp.user_id == user_id,
            FollowUp.status.in_(["scheduled", "draft_ready"]),
        )
    )
    if existing_active is not None:
        return existing_active

    max_seq = (
        db.scalar(
            select(func.max(FollowUp.sequence_number)).where(
                FollowUp.application_id == application_id
            )
        )
        or 0
    )
    base_time = ensure_utc(app_record.applied_at) if app_record.applied_at else utc_now()
    scheduled_for = base_time + timedelta(days=interval_days)

    fu = FollowUp(
        user_id=user_id,
        application_id=application_id,
        sequence_number=max_seq + 1,
        interval_days=interval_days,
        scheduled_for=scheduled_for,
        status="scheduled",
    )
    db.add(fu)
    app_record.follow_up_eligible = True
    app_record.follow_up_due_at = scheduled_for
    db.commit()
    db.refresh(fu)
    return fu


def process_due_followups(db: Session, *, user_id: str | None = None) -> dict[str, int]:
    """Generate personalized follow-up drafts for due follow-ups and cancel obsolete ones."""
    now = utc_now()
    stmt = select(FollowUp).where(
        FollowUp.status == "scheduled",
        FollowUp.scheduled_for <= now,
    )
    if user_id:
        stmt = stmt.where(FollowUp.user_id == user_id)

    due_items = list(db.scalars(stmt).all())
    drafted = 0
    cancelled = 0

    for fu in due_items:
        app_record = db.scalar(select(Application).where(Application.id == fu.application_id))
        if app_record is None or app_record.status in STOP_FOLLOWUP_STATUSES:
            fu.status = "cancelled"
            fu.cancel_reason = (
                f"Application status is '{app_record.status}'"
                if app_record
                else "Application removed"
            )
            cancelled += 1
            continue

        user = db.scalar(select(User).where(User.id == fu.user_id))
        if user is None:
            continue

        from app.services.email_service import generate_application_draft

        draft = generate_application_draft(
            db,
            user=user,
            payload=EmailDraftGenerateRequest(
                application_id=app_record.id,
                job_listing_id=app_record.job_listing_id,
                recruiter_contact_id=app_record.recruiter_contact_id,
                draft_type="follow_up",
                template_key="follow_up_polite",
            ),
        )
        fu.email_draft_id = draft.id
        fu.status = "draft_ready"
        create_notification(
            db,
            user_id=fu.user_id,
            kind="approval_required",
            title=f"Follow-up draft ready: {app_record.company_name}",
            message=f"Review and approve follow-up #{fu.sequence_number} for {app_record.job_title}.",
            resource_type="follow_up",
            resource_id=fu.id,
        )
        drafted += 1

    db.commit()
    return {"drafted": drafted, "cancelled": cancelled}


def send_followup(
    db: Session,
    *,
    user: User,
    followup_id: str,
    user_approved_send: bool,
    outcome_notes: str | None = None,
    gmail_client: httpx.Client | None = None,
) -> FollowUp:
    """Send an approved follow-up message once and prevent duplicate follow-up sends."""
    fu = db.scalar(
        select(FollowUp).where(
            FollowUp.id == followup_id,
            FollowUp.user_id == user.id,
        )
    )
    if fu is None:
        raise FollowUpRuleError("Follow-up not found")
    if fu.status == "sent":
        raise FollowUpRuleError("Duplicate send prevented: this follow-up was already sent.")
    if fu.status == "cancelled":
        raise FollowUpRuleError("Cannot send a cancelled follow-up.")
    if not user_approved_send:
        raise FollowUpRuleError(
            "Explicit user_approved_send=true is required to send a follow-up."
        )

    app_record = db.scalar(select(Application).where(Application.id == fu.application_id))
    if app_record is None or app_record.status in STOP_FOLLOWUP_STATUSES:
        fu.status = "cancelled"
        fu.cancel_reason = "Application status updated before send"
        db.commit()
        raise FollowUpRuleError(
            "Follow-up cancelled because a response or terminal status was already recorded."
        )

    if fu.email_draft_id is None:
        from app.services.email_service import generate_application_draft

        draft = generate_application_draft(
            db,
            user=user,
            payload=EmailDraftGenerateRequest(
                application_id=app_record.id,
                job_listing_id=app_record.job_listing_id,
                recruiter_contact_id=app_record.recruiter_contact_id,
                draft_type="follow_up",
                template_key="follow_up_polite",
            ),
        )
        fu.email_draft_id = draft.id
    else:
        draft = db.scalar(select(EmailDraft).where(EmailDraft.id == fu.email_draft_id))
        if draft is None:
            raise FollowUpRuleError("Linked email draft not found")

    from app.services.email_service import send_draft

    send_draft(
        db,
        user_id=user.id,
        draft_id=draft.id,
        payload=EmailDraftSendRequest(
            user_approved_send=True,
            confirm_unverified_recipient=True,
            idempotency_key=f"followup-send-{fu.id}",
        ),
        client=gmail_client,
    )

    now = utc_now()
    fu.status = "sent"
    fu.sent_at = now
    fu.outcome_notes = outcome_notes
    app_record.follow_up_eligible = False
    app_record.follow_up_due_at = None
    app_record.last_activity_at = now

    record_audit_event(
        db,
        user_id=user.id,
        action="followup.sent",
        resource_type="follow_up",
        resource_id=fu.id,
        details={"application_id": app_record.id, "sequence": fu.sequence_number},
    )
    db.commit()
    db.refresh(fu)
    return fu


def list_followups(db: Session, user_id: str) -> list[FollowUp]:
    stmt = (
        select(FollowUp)
        .where(FollowUp.user_id == user_id)
        .order_by(FollowUp.scheduled_for.asc())
    )
    return list(db.scalars(stmt).all())
