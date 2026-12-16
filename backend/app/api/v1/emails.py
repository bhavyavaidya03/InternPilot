from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.email import EmailDraft
from app.models.user import User
from app.schemas.email import (
    EmailDraftGenerateRequest,
    EmailDraftResponse,
    EmailDraftSendRequest,
    EmailDraftUpdateRequest,
    EmailTemplateInfo,
    GmailAuthorizeResponse,
    GmailStatusResponse,
)
from app.services.email_service import (
    EMAIL_TEMPLATES,
    EmailDraftNotFoundError,
    EmailDraftRuleError,
    build_mailto_url,
    generate_application_draft,
    list_drafts,
    push_draft_to_gmail,
    send_draft,
    update_draft,
)
from app.services.gmail_service import (
    GmailIntegrationError,
    build_gmail_authorize_url,
    complete_gmail_oauth_callback,
    get_gmail_status,
    revoke_gmail_connection,
)

router = APIRouter(tags=["emails"])


def _serialize_draft(draft: EmailDraft) -> EmailDraftResponse:
    data = EmailDraftResponse.model_validate(draft).model_dump()
    data["mailto_url"] = build_mailto_url(draft.recipient_email, draft.subject, draft.body)
    return EmailDraftResponse(**data)


@router.get("/integrations/gmail/status", response_model=GmailStatusResponse)
def read_gmail_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GmailStatusResponse:
    """Return Gmail connection status and setup guidance without exposing tokens."""
    return GmailStatusResponse(**get_gmail_status(db, current_user.id))


@router.get("/integrations/gmail/authorize", response_model=GmailAuthorizeResponse)
def authorize_gmail(
    current_user: User = Depends(get_current_user),
) -> GmailAuthorizeResponse:
    """Generate a Google OAuth2 authorization URL with minimal Gmail scopes."""
    try:
        url = build_gmail_authorize_url(current_user.id)
    except GmailIntegrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return GmailAuthorizeResponse(authorization_url=url)


@router.get("/integrations/gmail/callback", response_model=GmailStatusResponse)
def gmail_callback(
    code: str = Query(...),
    state: str = Query(...),
    db: Session = Depends(get_db),
) -> GmailStatusResponse:
    """Handle Google OAuth2 callback and store encrypted tokens."""
    try:
        conn = complete_gmail_oauth_callback(db, code=code, state=state)
    except (GmailIntegrationError, ValueError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    return GmailStatusResponse(**get_gmail_status(db, conn.user_id))


@router.delete("/integrations/gmail", status_code=status.HTTP_204_NO_CONTENT)
def disconnect_gmail(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    """Revoke connected Gmail access and wipe stored tokens."""
    revoke_gmail_connection(db, current_user.id)


@router.get("/emails/templates", response_model=list[EmailTemplateInfo])
def read_email_templates() -> list[EmailTemplateInfo]:
    """List available ATS-conscious email templates."""
    return EMAIL_TEMPLATES


@router.get("/emails/drafts", response_model=list[EmailDraftResponse])
def read_email_drafts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[EmailDraftResponse]:
    """List generated and sent email drafts for the authenticated user."""
    return [_serialize_draft(d) for d in list_drafts(db, current_user.id)]


@router.post("/emails/drafts", response_model=EmailDraftResponse, status_code=status.HTTP_201_CREATED)
def generate_draft(
    payload: EmailDraftGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailDraftResponse:
    """Generate a personalized, editable application or follow-up email draft."""
    try:
        draft = generate_application_draft(db, user=current_user, payload=payload)
    except EmailDraftNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return _serialize_draft(draft)


@router.patch("/emails/drafts/{draft_id}", response_model=EmailDraftResponse)
def edit_draft(
    draft_id: str,
    payload: EmailDraftUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailDraftResponse:
    """Edit recipient, subject, body, or resume attachment on a draft."""
    try:
        draft = update_draft(db, user_id=current_user.id, draft_id=draft_id, payload=payload)
    except EmailDraftNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except EmailDraftRuleError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _serialize_draft(draft)


@router.post("/emails/drafts/{draft_id}/gmail-draft", response_model=EmailDraftResponse)
def save_to_gmail_draft(
    draft_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailDraftResponse:
    """Create a Gmail draft (never sends or marks as sent)."""
    try:
        draft = push_draft_to_gmail(db, user_id=current_user.id, draft_id=draft_id)
    except EmailDraftNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (EmailDraftRuleError, GmailIntegrationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _serialize_draft(draft)


@router.post("/emails/drafts/{draft_id}/send", response_model=EmailDraftResponse)
def approve_and_send_draft(
    draft_id: str,
    payload: EmailDraftSendRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> EmailDraftResponse:
    """Send a draft through Gmail with explicit user approval."""
    try:
        draft = send_draft(db, user_id=current_user.id, draft_id=draft_id, payload=payload)
    except EmailDraftNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except (EmailDraftRuleError, GmailIntegrationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return _serialize_draft(draft)
