from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.resume import (
    ResumeDetailResponse,
    ResumeSummaryResponse,
    ResumeUpdateRequest,
)
from app.services.resume_parser import UnsupportedResumeFileError
from app.services.resume_service import (
    ResumeNotFoundError,
    delete_resume,
    get_resume_for_user,
    list_resumes,
    update_resume,
    upload_resume,
)

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", response_model=ResumeDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_resume(
    file: UploadFile = File(...),
    label: str | None = Form(default=None),
    is_primary: bool | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeDetailResponse:
    """Upload, validate, and parse a PDF, DOCX, or TXT resume."""
    content = await file.read()
    try:
        resume = upload_resume(
            db,
            user_id=current_user.id,
            filename=file.filename or "resume.txt",
            content_type=file.content_type,
            content=content,
            label=label,
            is_primary=is_primary,
        )
    except UnsupportedResumeFileError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return ResumeDetailResponse.model_validate(resume)


@router.get("", response_model=list[ResumeSummaryResponse])
def read_resumes(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ResumeSummaryResponse]:
    """List resumes uploaded by the authenticated user."""
    resumes = list_resumes(db, current_user.id)
    return [ResumeSummaryResponse.model_validate(r) for r in resumes]


@router.get("/{resume_id}", response_model=ResumeDetailResponse)
def read_resume_detail(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeDetailResponse:
    """Fetch resume metadata and extracted text for a single resume."""
    try:
        resume = get_resume_for_user(db, current_user.id, resume_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResumeDetailResponse.model_validate(resume)


@router.patch("/{resume_id}", response_model=ResumeSummaryResponse)
def patch_resume(
    resume_id: str,
    payload: ResumeUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ResumeSummaryResponse:
    """Rename a resume version or set it as primary."""
    try:
        resume = update_resume(db, user_id=current_user.id, resume_id=resume_id, payload=payload)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return ResumeSummaryResponse.model_validate(resume)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_resume(
    resume_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Delete a resume version owned by the user."""
    try:
        delete_resume(db, user_id=current_user.id, resume_id=resume_id)
    except ResumeNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
