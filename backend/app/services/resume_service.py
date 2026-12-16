import hashlib
import uuid
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.resume import Resume
from app.schemas.resume import ResumeUpdateRequest
from app.services.audit_service import record_audit_event
from app.services.resume_parser import (
    parse_resume_content,
    validate_resume_bytes,
)


class ResumeNotFoundError(ValueError):
    """Raised when a resume does not exist or belongs to another user."""


def _user_upload_dir(user_id: str) -> Path:
    settings = get_settings()
    target = settings.UPLOAD_DIR.resolve() / user_id
    target.mkdir(parents=True, exist_ok=True)
    return target


def upload_resume(
    db: Session,
    *,
    user_id: str,
    filename: str,
    content_type: str | None,
    content: bytes,
    label: str | None = None,
    is_primary: bool | None = None,
) -> Resume:
    """Validate, store, parse, and version an uploaded resume."""
    settings = get_settings()
    max_bytes = settings.MAX_RESUME_SIZE_MB * 1024 * 1024
    ext = validate_resume_bytes(filename, content, max_bytes=max_bytes)

    parsed = parse_resume_content(ext, content)
    sha256_hash = hashlib.sha256(content).hexdigest()

    current_max_version = db.scalar(
        select(func.max(Resume.version)).where(Resume.user_id == user_id)
    )
    next_version = (current_max_version or 0) + 1

    existing_count = db.scalar(
        select(func.count(Resume.id)).where(Resume.user_id == user_id)
    ) or 0
    should_be_primary = is_primary if is_primary is not None else (existing_count == 0)

    stored_filename = f"{uuid.uuid4()}{ext}"
    file_path = _user_upload_dir(user_id) / stored_filename
    file_path.write_bytes(content)

    if should_be_primary:
        db.execute(
            update(Resume).where(Resume.user_id == user_id).values(is_primary=False)
        )

    safe_original_name = Path(filename).name[:255] or f"resume{ext}"
    resolved_label = (label or Path(safe_original_name).stem or f"Resume v{next_version}").strip()[:150]

    resume = Resume(
        user_id=user_id,
        label=resolved_label,
        original_filename=safe_original_name,
        stored_filename=stored_filename,
        content_type=(content_type or "application/octet-stream")[:120],
        file_size_bytes=len(content),
        sha256_hash=sha256_hash,
        version=next_version,
        is_primary=should_be_primary,
        parse_status=parsed.parse_status,
        extracted_text=parsed.extracted_text,
        parsed_data=parsed.parsed_data,
    )
    db.add(resume)
    db.flush()

    record_audit_event(
        db,
        user_id=user_id,
        action="resume.upload",
        resource_type="resume",
        resource_id=resume.id,
        details={
            "version": resume.version,
            "is_primary": resume.is_primary,
            "parse_status": resume.parse_status,
            "file_size_bytes": resume.file_size_bytes,
        },
    )
    db.commit()
    db.refresh(resume)
    return resume


def list_resumes(db: Session, user_id: str) -> list[Resume]:
    """List all resumes owned by the authenticated user."""
    stmt = (
        select(Resume)
        .where(Resume.user_id == user_id)
        .order_by(Resume.is_primary.desc(), Resume.version.desc())
    )
    return list(db.scalars(stmt).all())


def get_resume_for_user(db: Session, user_id: str, resume_id: str) -> Resume:
    """Fetch a single resume strictly scoped to user_id."""
    resume = db.scalar(
        select(Resume).where(Resume.id == resume_id, Resume.user_id == user_id)
    )
    if resume is None:
        raise ResumeNotFoundError("Resume not found")
    return resume


def update_resume(
    db: Session,
    *,
    user_id: str,
    resume_id: str,
    payload: ResumeUpdateRequest,
) -> Resume:
    """Update resume label or primary designation."""
    resume = get_resume_for_user(db, user_id, resume_id)

    if payload.label is not None:
        resume.label = payload.label.strip()

    if payload.is_primary is True:
        db.execute(
            update(Resume).where(Resume.user_id == user_id).values(is_primary=False)
        )
        resume.is_primary = True
    elif payload.is_primary is False:
        resume.is_primary = False

    record_audit_event(
        db,
        user_id=user_id,
        action="resume.update",
        resource_type="resume",
        resource_id=resume.id,
        details={"is_primary": resume.is_primary, "label": resume.label},
    )
    db.commit()
    db.refresh(resume)
    return resume


def delete_resume(db: Session, *, user_id: str, resume_id: str) -> None:
    """Delete a user's resume record and its stored file on disk."""
    resume = get_resume_for_user(db, user_id, resume_id)
    was_primary = resume.is_primary
    stored_path = _user_upload_dir(user_id) / resume.stored_filename

    db.delete(resume)
    db.flush()

    if was_primary:
        fallback = db.scalar(
            select(Resume)
            .where(Resume.user_id == user_id)
            .order_by(Resume.version.desc())
        )
        if fallback is not None:
            fallback.is_primary = True

    record_audit_event(
        db,
        user_id=user_id,
        action="resume.delete",
        resource_type="resume",
        resource_id=resume_id,
    )
    db.commit()

    if stored_path.exists():
        stored_path.unlink(missing_ok=True)
