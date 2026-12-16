from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.profile import CareerPreference, CareerProfile
from app.schemas.profile import CareerPreferenceUpdate, CareerProfileUpdate
from app.services.audit_service import record_audit_event


def _dedupe_str_list(values: list[str]) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in values:
        item = raw.strip()
        if not item:
            continue
        key = item.lower()
        if key not in seen:
            seen.add(key)
            cleaned.append(item)
    return cleaned


def get_or_create_profile(db: Session, user_id: str) -> CareerProfile:
    """Return user's CareerProfile, initializing an empty one if absent."""
    profile = db.scalar(select(CareerProfile).where(CareerProfile.user_id == user_id))
    if profile is not None:
        return profile

    profile = CareerProfile(user_id=user_id)
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return profile


def update_profile(db: Session, user_id: str, payload: CareerProfileUpdate) -> CareerProfile:
    """Update user's career profile and record an audit event."""
    profile = get_or_create_profile(db, user_id)
    data = payload.model_dump()
    data["skills"] = _dedupe_str_list(data["skills"])

    for field_name, value in data.items():
        setattr(profile, field_name, value)

    record_audit_event(
        db,
        user_id=user_id,
        action="profile.update",
        resource_type="career_profile",
        resource_id=profile.id,
        details={"skills_count": len(profile.skills), "experience_level": profile.experience_level},
    )
    db.commit()
    db.refresh(profile)
    return profile


def get_or_create_preferences(db: Session, user_id: str) -> CareerPreference:
    """Return user's CareerPreference, initializing safe Review Mode defaults."""
    pref = db.scalar(select(CareerPreference).where(CareerPreference.user_id == user_id))
    if pref is not None:
        return pref

    pref = CareerPreference(
        user_id=user_id,
        work_modes=["remote", "hybrid", "onsite"],
        employment_types=["internship", "full_time", "entry_level"],
        automation_mode="review",
        require_approval_before_send=True,
        autonomous_enabled=False,
        automation_paused=False,
    )
    db.add(pref)
    db.commit()
    db.refresh(pref)
    return pref


def update_preferences(
    db: Session,
    user_id: str,
    payload: CareerPreferenceUpdate,
) -> CareerPreference:
    """Update preferences, exclusions, and automation safety settings."""
    if payload.automation_mode == "autonomous" and not payload.autonomous_enabled:
        raise ValueError(
            "Explicit autonomous_enabled=true authorization is required to activate autonomous mode."
        )

    pref = get_or_create_preferences(db, user_id)
    data = payload.model_dump()
    for list_field in (
        "preferred_roles",
        "preferred_industries",
        "preferred_categories",
        "preferred_locations",
        "excluded_companies",
        "excluded_industries",
        "excluded_roles",
        "excluded_keywords",
    ):
        data[list_field] = _dedupe_str_list(data[list_field])

    data["compensation_currency"] = data["compensation_currency"].strip().upper()

    for field_name, value in data.items():
        setattr(pref, field_name, value)

    record_audit_event(
        db,
        user_id=user_id,
        action="preferences.update",
        resource_type="career_preference",
        resource_id=pref.id,
        details={
            "automation_mode": pref.automation_mode,
            "autonomous_enabled": pref.autonomous_enabled,
            "automation_paused": pref.automation_paused,
        },
    )
    db.commit()
    db.refresh(pref)
    return pref
