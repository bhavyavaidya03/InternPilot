from pathlib import Path
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utc_now
from app.models.application import Application
from app.models.company import RecruiterContact
from app.models.email import EmailDraft
from app.models.job import JobListing
from app.models.resume import Resume
from app.models.user import User
from app.schemas.application import ApplicationSubmitRequest
from app.schemas.email import (
    EmailDraftGenerateRequest,
    EmailDraftSendRequest,
    EmailDraftUpdateRequest,
    EmailTemplateInfo,
)
from app.services.application_service import submit_application
from app.services.audit_service import record_audit_event
from app.services.gmail_service import (
    GmailIntegrationError,
    create_gmail_draft_remote,
    send_gmail_message_remote,
)
from app.services.profile_service import get_or_create_profile

EMAIL_TEMPLATES: list[EmailTemplateInfo] = [
    EmailTemplateInfo(
        key="ats_direct_application",
        name="ATS-Conscious Direct Application",
        description="Structured, concise application referencing verified skills, projects, and attached resume.",
        draft_type="application",
    ),
    EmailTemplateInfo(
        key="internship_inquiry",
        name="Student / Fresher Internship Application",
        description="Highlights coursework, projects, and availability for internship or entry-level roles.",
        draft_type="application",
    ),
    EmailTemplateInfo(
        key="experienced_referral_outreach",
        name="Professional Role Outreach",
        description="Focused outreach for junior/mid/senior candidates emphasizing measurable impact.",
        draft_type="application",
    ),
    EmailTemplateInfo(
        key="follow_up_polite",
        name="Polite Application Follow-Up",
        description="Respectful follow-up referencing the company, role, and original application date.",
        draft_type="follow_up",
    ),
]


class EmailDraftNotFoundError(ValueError):
    """Raised when an email draft does not exist for the current user."""


class EmailDraftRuleError(ValueError):
    """Raised when an email action violates approval, verification, or state rules."""


def build_mailto_url(recipient: str | None, subject: str, body: str) -> str:
    params = urlencode({"subject": subject, "body": body})
    target = recipient or ""
    return f"mailto:{target}?{params}"


def _resolve_resume_path(user_id: str, resume: Resume | None) -> tuple[Path | None, str | None]:
    if resume is None:
        return None, None
    settings = get_settings()
    path = settings.UPLOAD_DIR.resolve() / user_id / resume.stored_filename
    return (path if path.exists() else None), resume.original_filename


def _render_template(
    *,
    template_key: str,
    user: User,
    profile_skills: list[str],
    degree: str | None,
    institution: str | None,
    graduation_year: int | None,
    linkedin_url: str | None,
    github_url: str | None,
    job: JobListing | None,
    contact: RecruiterContact | None,
    applied_date_str: str | None,
    custom_note: str | None,
) -> tuple[str, str]:
    role_title = job.title if job else "Open Role"
    company_name = job.company_name if job else "your team"
    greeting_name = contact.full_name.split()[0] if (contact and contact.full_name) else "Hiring Team"
    skills_str = ", ".join(profile_skills[:6]) if profile_skills else "relevant foundational skills"

    links_lines = [
        line
        for line in (
            f"LinkedIn: {linkedin_url}" if linkedin_url else None,
            f"GitHub: {github_url}" if github_url else None,
        )
        if line
    ]
    links_block = ("\n" + "\n".join(links_lines)) if links_lines else ""
    note_block = f"\n{custom_note.strip()}\n" if custom_note else ""

    if template_key == "follow_up_polite":
        subject = f"Following up: Application for {role_title} — {user.full_name}"
        date_ref = f" on {applied_date_str}" if applied_date_str else ""
        body = (
            f"Dear {greeting_name},\n\n"
            f"I hope you are doing well. I am writing to kindly follow up on my application for the "
            f"{role_title} position at {company_name}, submitted{date_ref}.\n\n"
            f"I remain very interested in the opportunity and would be glad to share any additional "
            f"information if helpful.{note_block}\n\n"
            f"Thank you for your time and consideration.\n\n"
            f"Sincerely,\n{user.full_name}\n{user.email}{links_block}"
        )
        return subject, body

    if template_key == "internship_inquiry":
        edu_parts = [p for p in (degree, institution, str(graduation_year) if graduation_year else None) if p]
        edu_text = " at ".join(edu_parts[:2]) + (f" (Class of {graduation_year})" if graduation_year else "")
        edu_sentence = f"I am a {edu_text} student/graduate " if edu_text else "I am an aspiring candidate "
        subject = f"Application for {role_title} — {user.full_name}"
        body = (
            f"Dear {greeting_name},\n\n"
            f"I am writing to apply for the {role_title} opportunity at {company_name}.\n\n"
            f"{edu_sentence}with practical experience in {skills_str}. "
            f"My attached resume outlines my projects and technical background.{note_block}\n\n"
            f"I would welcome the opportunity to contribute to {company_name} and discuss how my background aligns with your team's needs.\n\n"
            f"Best regards,\n{user.full_name}\n{user.email}{links_block}"
        )
        return subject, body

    subject = f"Application: {role_title} at {company_name} — {user.full_name}"
    body = (
        f"Dear {greeting_name},\n\n"
        f"Please accept my application for the {role_title} position at {company_name}.\n\n"
        f"Key relevant qualifications from my profile include {skills_str}. "
        f"I have attached my resume for your review.{note_block}\n\n"
        f"Thank you for considering my application.\n\n"
        f"Sincerely,\n{user.full_name}\n{user.email}{links_block}"
    )
    return subject, body


def generate_application_draft(
    db: Session,
    *,
    user: User,
    payload: EmailDraftGenerateRequest,
) -> EmailDraft:
    """Generate and persist an editable local email draft using verified user & job data."""
    profile = get_or_create_profile(db, user.id)

    application: Application | None = None
    if payload.application_id:
        application = db.scalar(
            select(Application).where(
                Application.id == payload.application_id,
                Application.user_id == user.id,
            )
        )
        if application is None:
            raise EmailDraftNotFoundError("Application not found")

    job_id = payload.job_listing_id or (application.job_listing_id if application else None)
    job: JobListing | None = None
    if job_id:
        job = db.scalar(
            select(JobListing).where(JobListing.id == job_id, JobListing.user_id == user.id)
        )
        if job is None:
            raise EmailDraftNotFoundError("Job listing not found")

    resume_id = payload.resume_id or (application.resume_id if application else None)
    resume: Resume | None = None
    if resume_id:
        resume = db.scalar(
            select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id)
        )
    if resume is None:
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
    elif job is not None:
        contact = db.scalar(
            select(RecruiterContact)
            .where(
                RecruiterContact.user_id == user.id,
                RecruiterContact.company_id == job.company_id,
                RecruiterContact.email.is_not(None),
            )
            .order_by(RecruiterContact.verification_status.asc())
        )

    recipient_email = (
        str(payload.recipient_email)
        if payload.recipient_email
        else (contact.email if contact else None)
    )
    recipient_verif = (
        "manual"
        if payload.recipient_email
        else (contact.verification_status if contact else "manual")
    )

    applied_date_str = (
        application.applied_at.strftime("%Y-%m-%d")
        if (application and application.applied_at)
        else None
    )

    subject, body = _render_template(
        template_key=payload.template_key,
        user=user,
        profile_skills=profile.skills,
        degree=profile.highest_degree,
        institution=profile.institution,
        graduation_year=profile.graduation_year,
        linkedin_url=profile.linkedin_url,
        github_url=profile.github_url,
        job=job,
        contact=contact,
        applied_date_str=applied_date_str,
        custom_note=payload.custom_note,
    )

    draft = EmailDraft(
        user_id=user.id,
        application_id=application.id if application else None,
        job_listing_id=job.id if job else None,
        recruiter_contact_id=contact.id if contact else None,
        resume_id=resume.id if resume else None,
        draft_type=payload.draft_type,
        template_key=payload.template_key,
        recipient_email=recipient_email,
        recipient_verification_status=recipient_verif,
        subject=subject,
        body=body,
        attachment_filename=resume.original_filename if resume else None,
        status="local_draft",
    )
    db.add(draft)
    db.flush()

    record_audit_event(
        db,
        user_id=user.id,
        action="email.draft_create",
        resource_type="email_draft",
        resource_id=draft.id,
        details={"template_key": draft.template_key, "draft_type": draft.draft_type},
    )
    db.commit()
    db.refresh(draft)
    return draft


def list_drafts(db: Session, user_id: str) -> list[EmailDraft]:
    stmt = (
        select(EmailDraft)
        .where(EmailDraft.user_id == user_id)
        .order_by(EmailDraft.updated_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_draft_for_user(db: Session, user_id: str, draft_id: str) -> EmailDraft:
    draft = db.scalar(
        select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.user_id == user_id)
    )
    if draft is None:
        raise EmailDraftNotFoundError("Email draft not found")
    return draft


def update_draft(
    db: Session,
    *,
    user_id: str,
    draft_id: str,
    payload: EmailDraftUpdateRequest,
) -> EmailDraft:
    """Allow the user to inspect and edit draft fields before creating/sending in Gmail."""
    draft = get_draft_for_user(db, user_id, draft_id)
    if draft.status == "sent":
        raise EmailDraftRuleError("Sent emails cannot be edited.")

    if payload.recipient_email is not None:
        draft.recipient_email = str(payload.recipient_email)
        draft.recipient_verification_status = "manual"
    if payload.subject is not None:
        draft.subject = payload.subject.strip()
    if payload.body is not None:
        draft.body = payload.body
    if payload.resume_id is not None:
        resume = db.scalar(
            select(Resume).where(Resume.id == payload.resume_id, Resume.user_id == user_id)
        )
        if resume is None:
            raise EmailDraftNotFoundError("Selected resume not found")
        draft.resume_id = resume.id
        draft.attachment_filename = resume.original_filename

    db.commit()
    db.refresh(draft)
    return draft


def push_draft_to_gmail(
    db: Session,
    *,
    user_id: str,
    draft_id: str,
    client: httpx.Client | None = None,
) -> EmailDraft:
    """Create a draft in Gmail; status remains 'gmail_draft' and is NEVER reported as sent."""
    draft = get_draft_for_user(db, user_id, draft_id)
    if draft.status == "sent":
        raise EmailDraftRuleError("This email has already been sent.")
    if not draft.recipient_email:
        raise EmailDraftRuleError("Recipient email is required before creating a Gmail draft.")

    resume = (
        db.scalar(select(Resume).where(Resume.id == draft.resume_id, Resume.user_id == user_id))
        if draft.resume_id
        else None
    )
    att_path, att_name = _resolve_resume_path(user_id, resume)

    gmail_draft_id = create_gmail_draft_remote(
        db,
        user_id=user_id,
        to_email=draft.recipient_email,
        subject=draft.subject,
        body=draft.body,
        attachment_path=att_path,
        attachment_filename=att_name,
        client=client,
    )

    draft.gmail_draft_id = gmail_draft_id
    draft.status = "gmail_draft"
    draft.error_message = None

    record_audit_event(
        db,
        user_id=user_id,
        action="email.gmail_draft_created",
        resource_type="email_draft",
        resource_id=draft.id,
        details={"gmail_draft_id": gmail_draft_id},
    )
    db.commit()
    db.refresh(draft)
    return draft


def send_draft(
    db: Session,
    *,
    user_id: str,
    draft_id: str,
    payload: EmailDraftSendRequest,
    client: httpx.Client | None = None,
) -> EmailDraft:
    """Send an email draft through Gmail ONLY with explicit user approval."""
    draft = get_draft_for_user(db, user_id, draft_id)
    if draft.status == "sent":
        raise EmailDraftRuleError("Duplicate send prevented: this email was already sent.")
    if not payload.user_approved_send:
        raise EmailDraftRuleError(
            "Explicit user_approved_send=true confirmation is required before sending email."
        )
    if not draft.recipient_email:
        raise EmailDraftRuleError("Recipient email is required before sending.")
    if (
        draft.recipient_verification_status == "inferred_unverified"
        and not payload.confirm_unverified_recipient
    ):
        raise EmailDraftRuleError(
            "Recipient email is inferred/unverified. Confirm confirm_unverified_recipient=true or replace with a verified email."
        )

    resume = (
        db.scalar(select(Resume).where(Resume.id == draft.resume_id, Resume.user_id == user_id))
        if draft.resume_id
        else None
    )
    att_path, att_name = _resolve_resume_path(user_id, resume)

    try:
        message_id, thread_id = send_gmail_message_remote(
            db,
            user_id=user_id,
            to_email=draft.recipient_email,
            subject=draft.subject,
            body=draft.body,
            attachment_path=att_path,
            attachment_filename=att_name,
            client=client,
        )
    except GmailIntegrationError as exc:
        draft.status = "send_failed"
        draft.error_message = str(exc)
        db.commit()
        raise

    now = utc_now()
    draft.status = "sent"
    draft.user_approved_send = True
    draft.gmail_message_id = message_id
    draft.gmail_thread_id = thread_id
    draft.sent_at = now
    draft.error_message = None

    # If this email is an application email linked to an unsubmitted Application, record evidence!
    if draft.application_id and draft.draft_type == "application":
        app_record = db.scalar(
            select(Application).where(
                Application.id == draft.application_id,
                Application.user_id == user_id,
            )
        )
        if app_record is not None and app_record.status != "submitted":
            submit_application(
                db,
                user_id=user_id,
                application_id=app_record.id,
                payload=ApplicationSubmitRequest(
                    idempotency_key=payload.idempotency_key or f"gmail-send-{draft.id}",
                    outcome="submitted",
                    confirmation_id=message_id,
                    evidence={
                        "provider": "gmail",
                        "gmail_message_id": message_id,
                        "gmail_thread_id": thread_id,
                        "recipient": draft.recipient_email,
                    },
                ),
            )

    record_audit_event(
        db,
        user_id=user_id,
        action="email.sent",
        resource_type="email_draft",
        resource_id=draft.id,
        details={
            "gmail_message_id": message_id,
            "recipient": draft.recipient_email,
        },
    )
    db.commit()
    db.refresh(draft)
    return draft
