import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ai.client import generate_job_match_insights
from app.db.base import utc_now
from app.models.evaluation import JobMatch, VerificationEvidence
from app.models.job import JobListing
from app.models.profile import CareerPreference, CareerProfile
from app.models.resume import Resume
from app.services.audit_service import record_audit_event
from app.services.profile_service import get_or_create_preferences, get_or_create_profile
from app.services.resume_parser import KNOWN_SKILLS
from app.services.verification_service import evaluate_job_credibility

NO_SPONSORSHIP_PATTERNS = (
    r"\bno\s+(visa\s+)?sponsorship\b",
    r"\bunable\s+to\s+sponsor\b",
    r"\bwithout\s+(visa\s+)?sponsorship\b",
    r"\bmust\s+be\s+(a\s+)?(us|u\.s\.)\s+citizen\b",
)


def _extract_skills_from_text(text: str) -> list[str]:
    lowered = text.lower()
    found: list[str] = []
    for skill in KNOWN_SKILLS:
        pattern = rf"(?<![A-Za-z0-9]){re.escape(skill.lower())}(?![A-Za-z0-9])"
        if re.search(pattern, lowered):
            found.append(skill)
    return found


def _collect_user_verified_skills(profile: CareerProfile, resume: Resume | None) -> list[str]:
    """Collect ONLY skills present in the user's profile, projects, or uploaded resume."""
    seen: dict[str, str] = {}
    for skill in profile.skills:
        s = skill.strip()
        if s and s.lower() not in seen:
            seen[s.lower()] = s

    for proj in profile.projects:
        for tech in proj.get("technologies") or []:
            s = str(tech).strip()
            if s and s.lower() not in seen:
                seen[s.lower()] = s

    if resume is not None:
        for skill in resume.parsed_data.get("skills_detected") or []:
            s = str(skill).strip()
            if s and s.lower() not in seen:
                seen[s.lower()] = s

    return list(seen.values())


def _check_deterministic_eligibility(
    *,
    job: JobListing,
    profile: CareerProfile,
    preferences: CareerPreference,
) -> tuple[bool, list[str]]:
    """Evaluate hard eligibility rules & explicit user exclusions deterministically."""
    issues: list[str] = []
    title_lower = job.title.lower()
    company_lower = job.company_name.lower()
    desc_lower = job.description.lower()

    if job.freshness_status in {"expired", "closed", "unavailable"}:
        issues.append(f"Listing is '{job.freshness_status}' and cannot be applied to.")

    for excl_co in preferences.excluded_companies:
        if excl_co.lower() in company_lower:
            issues.append(f"Company '{job.company_name}' matches excluded company rule '{excl_co}'.")

    for excl_role in preferences.excluded_roles:
        if excl_role.lower() in title_lower:
            issues.append(f"Role '{job.title}' matches excluded role rule '{excl_role}'.")

    for excl_kw in preferences.excluded_keywords:
        kw = excl_kw.lower()
        if kw in title_lower or kw in desc_lower:
            issues.append(f"Listing contains excluded keyword '{excl_kw}'.")

    if (
        preferences.work_modes
        and job.work_mode != "unknown"
        and job.work_mode not in preferences.work_modes
    ):
        issues.append(
            f"Job work mode '{job.work_mode}' is outside preferred modes {preferences.work_modes}."
        )

    if (
        preferences.employment_types
        and job.employment_type != "unknown"
        and job.employment_type not in preferences.employment_types
    ):
        issues.append(
            f"Employment type '{job.employment_type}' is outside preferred types {preferences.employment_types}."
        )

    requires_sponsorship = bool(profile.work_authorization.get("requires_sponsorship"))
    if requires_sponsorship:
        for pat in NO_SPONSORSHIP_PATTERNS:
            if re.search(pat, desc_lower):
                issues.append(
                    "Job indicates no visa sponsorship / citizenship restriction while profile requires sponsorship."
                )
                break

    return len(issues) == 0, issues


def evaluate_job_for_user(
    db: Session,
    *,
    user_id: str,
    job: JobListing,
    resume_id: str | None = None,
) -> tuple[JobMatch, list[VerificationEvidence]]:
    """Run credibility verification, deterministic eligibility, and explainable resume matching."""
    profile = get_or_create_profile(db, user_id)
    preferences = get_or_create_preferences(db, user_id)

    resume: Resume | None = None
    if resume_id:
        resume = db.scalar(
            select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
        )
    if resume is None:
        resume = db.scalar(
            select(Resume)
            .where(Resume.user_id == user_id)
            .order_by(Resume.is_primary.desc(), Resume.version.desc())
        )

    # 1. Credibility verification (independent from suitability score!)
    verif_status, _, evidence_rows = evaluate_job_credibility(
        db,
        user_id=user_id,
        job=job,
    )

    # 2. Deterministic eligibility & exclusions
    eligibility_passed, eligibility_issues = _check_deterministic_eligibility(
        job=job,
        profile=profile,
        preferences=preferences,
    )

    # 3. Explainable skill & role matching (truthful, never fabricating skills)
    user_skills = _collect_user_verified_skills(profile, resume)
    user_skills_lower = {s.lower(): s for s in user_skills}

    req_text = "\n".join(job.required_qualifications) or job.description
    pref_text = "\n".join(job.preferred_qualifications)
    req_skills = _extract_skills_from_text(req_text)
    pref_skills = [
        s for s in _extract_skills_from_text(pref_text) if s not in req_skills
    ]
    all_jd_skills = req_skills + [s for s in pref_skills if s not in req_skills]

    matched_skills = [s for s in all_jd_skills if s.lower() in user_skills_lower]
    missing_skills = [s for s in all_jd_skills if s.lower() not in user_skills_lower]

    if req_skills:
        req_matched = sum(1 for s in req_skills if s.lower() in user_skills_lower)
        req_component = (req_matched / len(req_skills)) * 60.0
    else:
        req_component = 35.0 if user_skills else 15.0

    if pref_skills:
        pref_matched = sum(1 for s in pref_skills if s.lower() in user_skills_lower)
        pref_component = (pref_matched / len(pref_skills)) * 20.0
    else:
        pref_component = 12.0 if matched_skills else 8.0

    # Role/Title alignment against preferred_roles or headline
    role_targets = preferences.preferred_roles or ([profile.headline] if profile.headline else [])
    title_tokens = set(re.findall(r"[a-z0-9]+", job.title.lower()))
    best_role_overlap = 0.0
    for target in role_targets:
        target_tokens = set(re.findall(r"[a-z0-9]+", target.lower()))
        if target_tokens:
            overlap = len(title_tokens & target_tokens) / len(target_tokens)
            best_role_overlap = max(best_role_overlap, overlap)
    role_component = (best_role_overlap * 20.0) if role_targets else 10.0

    raw_score = round(min(100.0, max(0.0, req_component + pref_component + role_component)))

    # 4. AI/deterministic requirement & suggestion synthesis
    insights = generate_job_match_insights(
        job_title=job.title,
        company_name=job.company_name,
        job_description=job.description,
        required_qualifications=job.required_qualifications,
        preferred_qualifications=job.preferred_qualifications,
        user_skills=user_skills,
        matched_skills=matched_skills,
        missing_skills=missing_skills,
        has_resume=resume is not None,
    )

    methodology = (
        f"Score {raw_score}/100 computed deterministically: "
        f"required skills ({round(req_component, 1)}/60), "
        f"preferred skills ({round(pref_component, 1)}/20), "
        f"role alignment ({round(role_component, 1)}/20). "
        f"Insights via {insights.provider_used}."
    )

    review_reasons: list[str] = []
    if not eligibility_passed:
        recommendation = "unsuitable"
        review_reasons.extend(eligibility_issues)
    elif verif_status == "high_risk":
        recommendation = "requires_review"
        review_reasons.append(
            "High-risk authenticity signals detected; withheld from automated application."
        )
    elif verif_status == "needs_review":
        recommendation = "requires_review"
        review_reasons.append(
            "Employer authenticity verification is incomplete or inconclusive."
        )
    elif resume is None:
        recommendation = "requires_review"
        review_reasons.append("No resume uploaded yet to verify application readiness.")
    elif raw_score >= 60:
        recommendation = "suitable"
    elif raw_score >= 40:
        recommendation = "requires_review"
        review_reasons.append(f"Moderate match score ({raw_score}/100) with missing skills.")
    else:
        recommendation = "unsuitable"
        review_reasons.append(f"Low match score ({raw_score}/100) against job requirements.")

    # Upsert JobMatch
    match = db.scalar(
        select(JobMatch).where(
            JobMatch.user_id == user_id,
            JobMatch.job_listing_id == job.id,
        )
    )
    if match is None:
        match = JobMatch(user_id=user_id, job_listing_id=job.id)
        db.add(match)

    match.resume_id = resume.id if resume else None
    match.match_score = raw_score
    match.eligibility_passed = eligibility_passed
    match.eligibility_issues = eligibility_issues
    match.matched_skills = matched_skills
    match.missing_skills = missing_skills
    match.mandatory_requirements = insights.mandatory_requirements
    match.desirable_requirements = insights.desirable_requirements
    match.recommendation = recommendation
    match.review_reasons = review_reasons
    match.methodology_explanation = methodology
    match.improvement_suggestions = insights.improvement_suggestions

    # Update job processing status cleanly
    if not eligibility_passed:
        job.processing_status = "closed" if job.freshness_status in {"expired", "closed"} else "ineligible"
    elif recommendation == "requires_review" or verif_status != "verified_high_confidence":
        job.processing_status = "pending_review"
    elif recommendation == "suitable":
        job.processing_status = "eligible"
    else:
        job.processing_status = "ineligible"

    record_audit_event(
        db,
        user_id=user_id,
        action="job.evaluate",
        resource_type="job_listing",
        resource_id=job.id,
        details={
            "match_score": match.match_score,
            "eligibility_passed": eligibility_passed,
            "verification_status": verif_status,
            "recommendation": recommendation,
            "processing_status": job.processing_status,
        },
    )
    db.commit()
    db.refresh(match)
    db.refresh(job)
    return match, evidence_rows


def decide_pending_review(
    db: Session,
    *,
    user_id: str,
    job: JobListing,
    decision: str,
    notes: str | None = None,
) -> JobMatch:
    """Record user's explicit approve/reject decision on a pending-review opportunity."""
    match = db.scalar(
        select(JobMatch).where(
            JobMatch.user_id == user_id,
            JobMatch.job_listing_id == job.id,
        )
    )
    if match is None:
        raise ValueError("Job must be evaluated before recording a review decision.")

    if decision == "approve":
        if not match.eligibility_passed:
            raise ValueError(
                "Cannot approve an opportunity that failed mandatory eligibility or exclusion rules."
            )
        match.user_decision = "approved"
        job.processing_status = "eligible"
    elif decision == "reject":
        match.user_decision = "rejected"
        job.processing_status = "ineligible"
    else:
        raise ValueError("Decision must be 'approve' or 'reject'.")

    match.user_decision_notes = notes
    match.decided_at = utc_now()

    record_audit_event(
        db,
        user_id=user_id,
        action="review.decision",
        resource_type="job_listing",
        resource_id=job.id,
        details={"decision": decision, "notes": notes},
    )
    db.commit()
    db.refresh(match)
    db.refresh(job)
    return match
