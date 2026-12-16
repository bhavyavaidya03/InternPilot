import base64
import mimetypes
import uuid
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    decrypt_secret,
    encrypt_secret,
)
from app.db.base import utc_now
from app.models.email import OAuthConnection
from app.services.audit_service import record_audit_event

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.send",
]
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"

GMAIL_SETUP_HELP = (
    "To enable Gmail OAuth, create OAuth 2.0 Web Client credentials in Google Cloud Console, "
    "enable the Gmail API, and set GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI in .env."
)


class GmailIntegrationError(ValueError):
    """Raised when Gmail OAuth is unconfigured, disconnected, or API call fails."""


def is_gmail_configured() -> bool:
    settings = get_settings()
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def get_gmail_status(db: Session, user_id: str) -> dict[str, object]:
    """Return safe Gmail connection status without exposing any secret tokens."""
    configured = is_gmail_configured()
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    if conn is None or conn.status != "connected":
        return {
            "configured": configured,
            "connected": False,
            "status": conn.status if conn else "disconnected",
            "account_email": conn.account_email if conn else None,
            "scopes": [],
            "setup_instructions": None if configured else GMAIL_SETUP_HELP,
        }

    return {
        "configured": configured,
        "connected": True,
        "status": conn.status,
        "account_email": conn.account_email,
        "scopes": conn.scopes,
        "setup_instructions": None,
    }


def build_gmail_authorize_url(user_id: str) -> str:
    """Build Google OAuth2 authorization URL with minimal Gmail scopes and signed state."""
    if not is_gmail_configured():
        raise GmailIntegrationError(GMAIL_SETUP_HELP)

    settings = get_settings()
    state = create_access_token(
        subject=user_id,
        extra_claims={"purpose": "gmail_oauth", "nonce": str(uuid.uuid4())},
    )
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


def complete_gmail_oauth_callback(
    db: Session,
    *,
    code: str,
    state: str,
    client: httpx.Client | None = None,
) -> OAuthConnection:
    """Validate OAuth state, exchange authorization code, and store encrypted tokens."""
    if not is_gmail_configured():
        raise GmailIntegrationError(GMAIL_SETUP_HELP)

    claims = decode_access_token(state)
    if claims.get("purpose") != "gmail_oauth":
        raise GmailIntegrationError("Invalid OAuth state token.")
    user_id = claims.get("sub")
    if not isinstance(user_id, str) or not user_id:
        raise GmailIntegrationError("Missing user subject in OAuth state.")

    settings = get_settings()
    own_client = client is None
    http = client or httpx.Client(timeout=15.0)
    try:
        token_resp = http.post(
            GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": settings.GOOGLE_REDIRECT_URI,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        token_data = token_resp.json()

        access_token = token_data["access_token"]
        refresh_token = token_data.get("refresh_token")
        expires_in = int(token_data.get("expires_in", 3600))
        scopes = str(token_data.get("scope", " ".join(GMAIL_SCOPES))).split()

        account_email: str | None = None
        try:
            profile_resp = http.get(
                f"{GMAIL_API_BASE}/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if profile_resp.status_code == 200:
                account_email = profile_resp.json().get("emailAddress")
        except httpx.HTTPError:
            account_email = None
    except httpx.HTTPError as exc:
        raise GmailIntegrationError(f"Failed to exchange Gmail OAuth code: {exc}") from exc
    finally:
        if own_client:
            http.close()

    now = utc_now()
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    if conn is None:
        conn = OAuthConnection(
            user_id=user_id,
            provider="gmail",
            encrypted_access_token=encrypt_secret(access_token),
        )
        db.add(conn)
    else:
        conn.encrypted_access_token = encrypt_secret(access_token)

    if refresh_token:
        conn.encrypted_refresh_token = encrypt_secret(refresh_token)
    conn.account_email = account_email or conn.account_email
    conn.scopes = scopes
    conn.token_expires_at = now + timedelta(seconds=expires_in)
    conn.status = "connected"
    conn.connected_at = now
    conn.revoked_at = None

    record_audit_event(
        db,
        user_id=user_id,
        action="gmail.connect",
        resource_type="oauth_connection",
        details={"account_email": conn.account_email, "scopes": scopes},
    )
    db.commit()
    db.refresh(conn)
    return conn


def revoke_gmail_connection(db: Session, user_id: str) -> None:
    """Revoke and wipe stored Gmail OAuth tokens for the user."""
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
        )
    )
    if conn is None:
        return

    conn.status = "revoked"
    conn.encrypted_access_token = ""
    conn.encrypted_refresh_token = None
    conn.revoked_at = utc_now()

    record_audit_event(
        db,
        user_id=user_id,
        action="gmail.disconnect",
        resource_type="oauth_connection",
        resource_id=conn.id,
    )
    db.commit()


def _get_valid_access_token(
    db: Session,
    *,
    user_id: str,
    client: httpx.Client,
) -> str:
    conn = db.scalar(
        select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == "gmail",
            OAuthConnection.status == "connected",
        )
    )
    if conn is None or not conn.encrypted_access_token:
        raise GmailIntegrationError("Gmail is not connected. Connect your Gmail account first.")

    now = utc_now()
    expires_at = conn.token_expires_at
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=UTC)

    if expires_at is None or expires_at > now + timedelta(seconds=60):
        return decrypt_secret(conn.encrypted_access_token)

    if not conn.encrypted_refresh_token or not is_gmail_configured():
        conn.status = "expired"
        db.commit()
        raise GmailIntegrationError("Gmail access token expired. Reconnect your Gmail account.")

    settings = get_settings()
    refresh_token = decrypt_secret(conn.encrypted_refresh_token)
    resp = client.post(
        GOOGLE_TOKEN_URL,
        data={
            "client_id": settings.GOOGLE_CLIENT_ID,
            "client_secret": settings.GOOGLE_CLIENT_SECRET,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
    )
    resp.raise_for_status()
    token_data = resp.json()
    new_access = token_data["access_token"]
    conn.encrypted_access_token = encrypt_secret(new_access)
    conn.token_expires_at = now + timedelta(seconds=int(token_data.get("expires_in", 3600)))
    db.commit()
    return new_access


def build_raw_mime_message(
    *,
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Path | None = None,
    attachment_filename: str | None = None,
) -> str:
    """Encode an RFC 2822 MIME email (with optional resume attachment) in base64url."""
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body)

    if attachment_path and attachment_path.exists():
        mime_type, _ = mimetypes.guess_type(attachment_filename or attachment_path.name)
        maintype, subtype = (mime_type or "application/octet-stream").split("/", 1)
        msg.add_attachment(
            attachment_path.read_bytes(),
            maintype=maintype,
            subtype=subtype,
            filename=attachment_filename or attachment_path.name,
        )

    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


def create_gmail_draft_remote(
    db: Session,
    *,
    user_id: str,
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Path | None = None,
    attachment_filename: str | None = None,
    client: httpx.Client | None = None,
) -> str:
    """Create a draft in Gmail (never sends the email) and return gmail_draft_id."""
    own_client = client is None
    http = client or httpx.Client(timeout=20.0)
    try:
        access_token = _get_valid_access_token(db, user_id=user_id, client=http)
        raw_msg = build_raw_mime_message(
            to_email=to_email,
            subject=subject,
            body=body,
            attachment_path=attachment_path,
            attachment_filename=attachment_filename,
        )
        resp = http.post(
            f"{GMAIL_API_BASE}/drafts",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"message": {"raw": raw_msg}},
        )
        resp.raise_for_status()
        return str(resp.json()["id"])
    except httpx.HTTPError as exc:
        raise GmailIntegrationError(f"Gmail draft creation failed: {exc}") from exc
    finally:
        if own_client:
            http.close()


def send_gmail_message_remote(
    db: Session,
    *,
    user_id: str,
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Path | None = None,
    attachment_filename: str | None = None,
    client: httpx.Client | None = None,
) -> tuple[str, str | None]:
    """Send an approved email via Gmail API and return (message_id, thread_id)."""
    own_client = client is None
    http = client or httpx.Client(timeout=20.0)
    try:
        access_token = _get_valid_access_token(db, user_id=user_id, client=http)
        raw_msg = build_raw_mime_message(
            to_email=to_email,
            subject=subject,
            body=body,
            attachment_path=attachment_path,
            attachment_filename=attachment_filename,
        )
        resp = http.post(
            f"{GMAIL_API_BASE}/messages/send",
            headers={"Authorization": f"Bearer {access_token}"},
            json={"raw": raw_msg},
        )
        resp.raise_for_status()
        data = resp.json()
        return str(data["id"]), data.get("threadId")
    except httpx.HTTPError as exc:
        raise GmailIntegrationError(f"Gmail send failed: {exc}") from exc
    finally:
        if own_client:
            http.close()
