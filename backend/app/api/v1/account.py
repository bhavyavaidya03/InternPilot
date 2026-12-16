from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.account import AccountDeleteRequest, OnboardingGuidanceResponse
from app.services.account_service import (
    build_onboarding_guidance,
    delete_user_account,
    export_user_data,
)

router = APIRouter(tags=["onboarding_and_account"])


@router.get("/onboarding/guidance", response_model=OnboardingGuidanceResponse)
def read_onboarding_guidance(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> OnboardingGuidanceResponse:
    """Return adaptive onboarding checklist, career guidance, and privacy notice."""
    return build_onboarding_guidance(db, current_user)


@router.get("/account/export")
def export_my_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Export all user-owned InternPilot data cleanly without secret tokens."""
    return export_user_data(db, current_user)


@router.delete("/account", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    payload: AccountDeleteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Permanently delete the authenticated user's account and uploaded files."""
    try:
        delete_user_account(
            db,
            user=current_user,
            password=payload.password,
            confirm_delete=payload.confirm_delete,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
