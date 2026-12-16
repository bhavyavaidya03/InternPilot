from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.user import User
from app.schemas.auth import UserRegisterRequest
from app.services.audit_service import record_audit_event


class EmailAlreadyExistsError(ValueError):
    """Raised when registering with an already-taken email."""


class InvalidCredentialsError(ValueError):
    """Raised when login credentials are invalid or account is inactive."""


def register_user(db: Session, payload: UserRegisterRequest) -> tuple[User, str]:
    """Create a new user account, record audit event, and issue a JWT."""
    normalized_email = payload.email.strip().lower()
    existing = db.scalar(select(User).where(User.email == normalized_email))
    if existing is not None:
        raise EmailAlreadyExistsError("An account with this email already exists")

    user = User(
        email=normalized_email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        is_active=True,
    )
    db.add(user)
    db.flush()

    record_audit_event(
        db,
        user_id=user.id,
        action="auth.register",
        resource_type="user",
        resource_id=user.id,
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(subject=user.id)
    return user, token


def authenticate_user(db: Session, email: str, password: str) -> tuple[User, str]:
    """Verify credentials and issue an access token."""
    normalized_email = email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None or not verify_password(password, user.hashed_password):
        record_audit_event(
            db,
            user_id=user.id if user else None,
            action="auth.login",
            outcome="failure",
            details={"email": normalized_email},
        )
        db.commit()
        raise InvalidCredentialsError("Invalid email or password")

    if not user.is_active:
        raise InvalidCredentialsError("Account is disabled")

    record_audit_event(
        db,
        user_id=user.id,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
    )
    db.commit()

    token = create_access_token(subject=user.id)
    return user, token
