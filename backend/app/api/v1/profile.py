from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.profile import (
    CareerPreferenceResponse,
    CareerPreferenceUpdate,
    CareerProfileResponse,
    CareerProfileUpdate,
)
from app.services.profile_service import (
    get_or_create_preferences,
    get_or_create_profile,
    update_preferences,
    update_profile,
)

router = APIRouter(tags=["profile"])


@router.get("/profile", response_model=CareerProfileResponse)
def read_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareerProfileResponse:
    """Get the authenticated user's career profile."""
    profile = get_or_create_profile(db, current_user.id)
    return CareerProfileResponse.model_validate(profile)


@router.put("/profile", response_model=CareerProfileResponse)
def save_profile(
    payload: CareerProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareerProfileResponse:
    """Update the authenticated user's career profile."""
    profile = update_profile(db, current_user.id, payload)
    return CareerProfileResponse.model_validate(profile)


@router.get("/preferences", response_model=CareerPreferenceResponse)
def read_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareerPreferenceResponse:
    """Get the authenticated user's job preferences, exclusions, and automation mode."""
    pref = get_or_create_preferences(db, current_user.id)
    return CareerPreferenceResponse.model_validate(pref)


@router.put("/preferences", response_model=CareerPreferenceResponse)
def save_preferences(
    payload: CareerPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CareerPreferenceResponse:
    """Update the authenticated user's job preferences and automation settings."""
    try:
        pref = update_preferences(db, current_user.id, payload)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    return CareerPreferenceResponse.model_validate(pref)
