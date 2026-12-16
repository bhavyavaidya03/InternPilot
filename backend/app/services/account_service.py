import shutil
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import verify_password
from app.models.application import (
    Application,
    ApplicationAttempt,
    ApplicationStatusHistory,
)
from app.models.audit_event import AuditEvent
from app.models.automation import AutomationSchedule, BackgroundTask, Notification
from app.models.company import Company, RecruiterContact
from app.models.email import EmailDraft, OAuthConnection
from app.models.evaluation import JobMatch, VerificationEvidence
from app.models.job import JobListing
from app.models.productivity import FocusSession, FollowUp, Task
from app.models.resume import Resume
from app.models.user import User
from app.schemas.account import (
    GuidanceTopic,
    OnboardingGuidanceResponse,
    OnboardingStep,
    PrivacyNotice,
)
from app.services.profile_service import get_or_create_preferences, get_or_create_profile


def build_onboarding_guidance(db: Session, user: User) -> OnboardingGuidanceResponse:
    """Build experience-adaptive onboarding checklist, guidance topics, and privacy notice."""
    profile = get_or_create_profile(db, user.id)
    prefs = get_or_create_preferences(db, user.id)

    resumes_count = (
        db.scalar(select(func.count(Resume.id)).where(Resume.user_id == user.id)) or 0
    )
    jobs_count = (
        db.scalar(select(func.count(JobListing.id)).where(JobListing.user_id == user.id)) or 0
    )
    eval_count = (
        db.scalar(select(func.count(JobMatch.id)).where(JobMatch.user_id == user.id)) or 0
    )
    apps_count = (
        db.scalar(select(func.count(Application.id)).where(Application.user_id == user.id)) or 0
    )
    gmail_connected = (
        db.scalar(
            select(func.count(OAuthConnection.id)).where(
                OAuthConnection.user_id == user.id,
                OAuthConnection.provider == "gmail",
                OAuthConnection.status == "connected",
            )
        )
        or 0
    ) > 0

    checklist = [
        OnboardingStep(
            key="profile",
            title="Complete Career Profile",
            description="Add your education, headline, skills, and work authorization details.",
            completed=bool(profile.skills and (profile.headline or profile.highest_degree)),
            target_section="profile",
        ),
        OnboardingStep(
            key="resume",
            title="Upload & Inspect Your Resume",
            description="Upload a PDF, DOCX, or TXT resume and verify extracted text and skills.",
            completed=resumes_count > 0,
            target_section="profile",
        ),
        OnboardingStep(
            key="preferences",
            title="Set Roles, Locations & Exclusions",
            description="Specify target roles, work modes, compensation expectations, and exclusions.",
            completed=bool(prefs.preferred_roles),
            target_section="profile",
        ),
        OnboardingStep(
            key="discovery",
            title="Discover & Evaluate Opportunities",
            description="Run permitted connectors or import jobs, then evaluate match and credibility.",
            completed=jobs_count > 0 and eval_count > 0,
            target_section="discovery",
        ),
        OnboardingStep(
            key="applications",
            title="Prepare & Track an Application",
            description="Prepare an application packet and confirm submission evidence in the tracker.",
            completed=apps_count > 0,
            target_section="applications",
        ),
        OnboardingStep(
            key="gmail",
            title="Connect Gmail (Optional)",
            description="Authorize minimal-scope Gmail access to save drafts or send approved emails.",
            completed=gmail_connected,
            target_section="emails",
        ),
    ]

    completed_count = sum(1 for step in checklist if step.completed)
    completion_percent = round((completed_count / len(checklist)) * 100)

    roles_hint = ", ".join(prefs.preferred_roles[:2]) if prefs.preferred_roles else "your target roles"
    if profile.experience_level in {"student", "fresher"}:
        tailored_tip = (
            f"Fresher Roadmap ({roles_hint}): Focus on highlighting concrete projects, internships, "
            "and verified foundational skills. Keep InternPilot in Review or Approval mode while calibrating preferences."
        )
    else:
        tailored_tip = (
            f"Experienced Candidate Roadmap ({profile.experience_level}, {roles_hint}): Emphasize measurable impact "
            "in your resume and use strict company/compensation exclusions before enabling Approval or Autonomous workflows."
        )

    topics = [
        GuidanceTopic(
            id="profile-and-resume",
            title="1. Career Profile & Resume Truthfulness",
            summary="Build an accurate foundation so matching and application prefill never misrepresent your background.",
            key_points=[
                "List only skills, projects, and coursework you can confidently discuss in an interview.",
                "Upload a clean text-selectable PDF or DOCX resume and verify the Extracted Text Preview.",
                "Keep separate resume versions for distinct role tracks (e.g., Backend vs. Data Analyst) and mark your primary default.",
            ],
        ),
        GuidanceTopic(
            id="preferences-and-exclusions",
            title="2. Defining Preferences & Mandatory Exclusions",
            summary="Hard rules protect you from wasting time on unsuitable or unwanted roles.",
            key_points=[
                "Configure preferred roles, industries, locations, and work modes (remote, hybrid, onsite).",
                "Use Excluded Companies, Roles, and Keywords (such as 'unpaid' or 'commission only') — deterministic rules always block excluded jobs.",
                "Specify work authorization and sponsorship needs so incompatible listings are flagged early.",
            ],
        ),
        GuidanceTopic(
            id="jd-and-scam-verification",
            title="3. Evaluating Job Descriptions & Spotting Suspicious Listings",
            summary="Match score measures skill alignment; verification evaluates employer trustworthiness separately.",
            key_points=[
                "Never pay registration fees, training deposits, or share bank/government ID numbers upfront.",
                "Watch for URL shorteners, non-HTTPS apply links, or messaging-only interviews (WhatsApp/Telegram only).",
                "Listings marked 'Needs Review' or 'High Risk' are automatically withheld from auto-apply.",
            ],
        ),
        GuidanceTopic(
            id="hr-contacts-and-outreach",
            title="4. Finding Official HR Contacts & Writing Emails",
            summary="Prioritize verified company-domain contacts and ATS-conscious communication.",
            key_points=[
                "Use the Company & HR Directory to scan official careers pages; InternPilot labels verified_official vs. public_unverified contacts honestly.",
                "Use 'Write Application Email' to generate concise, tailored drafts with your resume attached.",
                "Saving a Gmail draft never submits or sends an email until you explicitly approve sending.",
            ],
        ),
        GuidanceTopic(
            id="tracking-followups-automation",
            title="5. Match Scores, Tracking, Follow-Ups & Safe Automation",
            summary="Stay organized with confirmed statuses, polite follow-ups, and controlled background automation.",
            key_points=[
                "Match scores combine required skills (60%), preferred skills (20%), and role alignment (20%) transparently.",
                "Follow-ups automatically pause or cancel when you record a reply, interview, offer, or rejection.",
                "Start in Review Mode, graduate to Approval Mode, and enable Rule-Based Autonomous Mode only with explicit consent and a pause switch ready.",
            ],
        ),
    ]

    privacy_notice = PrivacyNotice(
        collected_data=[
            "Account credentials (email, Argon2 password hash)",
            "Career profile, preferences, exclusions, and uploaded resume files/extracted text",
            "Discovered jobs, company/recruiter contacts, evaluation evidence, applications, email drafts, tasks, and focus logs",
            "Encrypted Gmail OAuth tokens (if you choose to connect Gmail)",
        ],
        purpose=(
            "Your data is used solely to match opportunities, prepare applications, manage follow-ups/tasks, "
            "and run authorized background workflows within your isolated tenant account."
        ),
        controls=[
            "Pause or resume all background automation at any time from Automation & Logs.",
            "Revoke Gmail OAuth access and wipe stored tokens immediately from Email & Drafts.",
            "Export all your platform data as JSON or permanently delete your account and uploaded files below.",
        ],
    )

    return OnboardingGuidanceResponse(
        experience_level=profile.experience_level,
        completion_percent=completion_percent,
        tailored_tip=tailored_tip,
        checklist=checklist,
        topics=topics,
        privacy_notice=privacy_notice,
    )


def _rows_to_dicts(rows: list[Any], exclude: set[str] | None = None) -> list[dict[str, Any]]:
    excluded = exclude or set()
    output: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = {}
        for col in row.__table__.columns:
            if col.name in excluded:
                continue
            val = getattr(row, col.name)
            item[col.name] = val.isoformat() if hasattr(val, "isoformat") else val
        output.append(item)
    return output


def export_user_data(db: Session, user: User) -> dict[str, Any]:
    """Export all user-owned records safely without exposing password hashes or OAuth tokens."""
    profile = get_or_create_profile(db, user.id)
    prefs = get_or_create_preferences(db, user.id)

    return {
        "exported_for_user": _rows_to_dicts([user], exclude={"hashed_password"})[0],
        "career_profile": _rows_to_dicts([profile])[0],
        "career_preferences": _rows_to_dicts([prefs])[0],
        "resumes": _rows_to_dicts(
            list(db.scalars(select(Resume).where(Resume.user_id == user.id)).all()),
            exclude={"stored_filename"},
        ),
        "companies": _rows_to_dicts(
            list(db.scalars(select(Company).where(Company.user_id == user.id)).all())
        ),
        "recruiter_contacts": _rows_to_dicts(
            list(
                db.scalars(
                    select(RecruiterContact).where(RecruiterContact.user_id == user.id)
                ).all()
            )
        ),
        "job_listings": _rows_to_dicts(
            list(db.scalars(select(JobListing).where(JobListing.user_id == user.id)).all())
        ),
        "verification_evidence": _rows_to_dicts(
            list(
                db.scalars(
                    select(VerificationEvidence).where(VerificationEvidence.user_id == user.id)
                ).all()
            )
        ),
        "job_matches": _rows_to_dicts(
            list(db.scalars(select(JobMatch).where(JobMatch.user_id == user.id)).all())
        ),
        "applications": _rows_to_dicts(
            list(db.scalars(select(Application).where(Application.user_id == user.id)).all())
        ),
        "application_attempts": _rows_to_dicts(
            list(
                db.scalars(
                    select(ApplicationAttempt).where(ApplicationAttempt.user_id == user.id)
                ).all()
            )
        ),
        "application_status_history": _rows_to_dicts(
            list(
                db.scalars(
                    select(ApplicationStatusHistory).where(
                        ApplicationStatusHistory.user_id == user.id
                    )
                ).all()
            )
        ),
        "oauth_connections": _rows_to_dicts(
            list(
                db.scalars(
                    select(OAuthConnection).where(OAuthConnection.user_id == user.id)
                ).all()
            ),
            exclude={"encrypted_access_token", "encrypted_refresh_token"},
        ),
        "email_drafts": _rows_to_dicts(
            list(db.scalars(select(EmailDraft).where(EmailDraft.user_id == user.id)).all())
        ),
        "follow_ups": _rows_to_dicts(
            list(db.scalars(select(FollowUp).where(FollowUp.user_id == user.id)).all())
        ),
        "tasks": _rows_to_dicts(
            list(db.scalars(select(Task).where(Task.user_id == user.id)).all())
        ),
        "focus_sessions": _rows_to_dicts(
            list(db.scalars(select(FocusSession).where(FocusSession.user_id == user.id)).all())
        ),
        "automation_schedules": _rows_to_dicts(
            list(
                db.scalars(
                    select(AutomationSchedule).where(AutomationSchedule.user_id == user.id)
                ).all()
            )
        ),
        "background_tasks": _rows_to_dicts(
            list(
                db.scalars(
                    select(BackgroundTask).where(BackgroundTask.user_id == user.id)
                ).all()
            )
        ),
        "notifications": _rows_to_dicts(
            list(db.scalars(select(Notification).where(Notification.user_id == user.id)).all())
        ),
        "audit_events": _rows_to_dicts(
            list(db.scalars(select(AuditEvent).where(AuditEvent.user_id == user.id)).all())
        ),
    }


def delete_user_account(
    db: Session,
    *,
    user: User,
    password: str,
    confirm_delete: bool,
) -> None:
    """Permanently delete a user's account, cascaded DB records, and uploaded files."""
    if not confirm_delete:
        raise ValueError("Explicit confirm_delete=true is required to delete an account.")
    if not verify_password(password, user.hashed_password):
        raise PermissionError("Invalid password.")

    user_dir = get_settings().UPLOAD_DIR.resolve() / user.id
    db.delete(user)
    db.commit()

    if user_dir.exists():
        shutil.rmtree(user_dir, ignore_errors=True)
