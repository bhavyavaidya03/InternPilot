from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.email import OAuthConnection
from app.services.email_service import push_draft_to_gmail, send_draft
from app.schemas.email import EmailDraftSendRequest
from app.services.gmail_service import complete_gmail_oauth_callback


def _register_user(client: TestClient, email: str) -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Email User", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    data = reg.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def test_gmail_oauth_encryption_and_revoke_flow(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, headers = _register_user(client, "oauth@example.com")

    # Unconfigured by default -> honest setup guidance
    status_unconf = client.get("/api/v1/integrations/gmail/status", headers=headers).json()
    assert status_unconf["configured"] is False
    assert status_unconf["connected"] is False
    assert status_unconf["setup_instructions"]

    settings = get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")

    auth_resp = client.get("/api/v1/integrations/gmail/authorize", headers=headers)
    assert auth_resp.status_code == 200
    auth_url = auth_resp.json()["authorization_url"]
    parsed_qs = parse_qs(urlparse(auth_url).query)
    state_token = parsed_qs["state"][0]
    assert "gmail.compose" in parsed_qs["scope"][0]

    def oauth_handler(request: httpx.Request) -> httpx.Response:
        if "oauth2.googleapis.com/token" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "access_token": "ya29.secret-access",
                    "refresh_token": "1//secret-refresh",
                    "expires_in": 3600,
                    "scope": "https://www.googleapis.com/auth/gmail.compose https://www.googleapis.com/auth/gmail.send",
                },
            )
        if "gmail/v1/users/me/profile" in str(request.url):
            return httpx.Response(200, json={"emailAddress": "oauth@gmail.com"})
        return httpx.Response(404)

    conn = complete_gmail_oauth_callback(
        db_session,
        code="mock-auth-code",
        state=state_token,
        client=httpx.Client(transport=httpx.MockTransport(oauth_handler)),
    )
    assert conn.account_email == "oauth@gmail.com"
    assert conn.encrypted_access_token != "ya29.secret-access"

    status_conn = client.get("/api/v1/integrations/gmail/status", headers=headers).json()
    assert status_conn["connected"] is True
    assert "ya29" not in str(status_conn)

    # Revoke / disconnect
    del_resp = client.delete("/api/v1/integrations/gmail", headers=headers)
    assert del_resp.status_code == 204
    db_row = db_session.scalar(select(OAuthConnection).where(OAuthConnection.user_id == user_id))
    assert db_row is not None
    assert db_row.status == "revoked"
    assert db_row.encrypted_refresh_token is None


def test_draft_generation_gmail_draft_not_sent_and_approved_send(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, headers_a = _register_user(client, "sender@example.com")
    _, headers_b = _register_user(client, "otheremail@example.com")

    client.put(
        "/api/v1/profile",
        headers=headers_a,
        json={"skills": ["Python", "FastAPI"], "highest_degree": "B.Tech", "institution": "IIT"},
    )
    client.post(
        "/api/v1/resumes",
        headers=headers_a,
        files={"file": ("resume.txt", b"Skills: Python, FastAPI", "text/plain")},
    )
    comp = client.post(
        "/api/v1/companies",
        headers=headers_a,
        json={"name": "Orbit Labs", "website_url": "https://orbit.example.com"},
    ).json()
    client.post(
        "/api/v1/contacts",
        headers=headers_a,
        json={
            "company_id": comp["id"],
            "full_name": "Riya Sen",
            "email": "careers@orbit.example.com",
            "source_url": "https://orbit.example.com/careers",
            "verification_status": "verified_official",
        },
    )
    job = client.post(
        "/api/v1/jobs/import",
        headers=headers_a,
        json={
            "title": "Backend Intern",
            "company_name": "Orbit Labs",
            "application_method": "email",
            "description": "Python and FastAPI backend internship.",
        },
    ).json()
    app_rec = client.post(
        "/api/v1/applications/prepare",
        headers=headers_a,
        json={"job_listing_id": job["id"], "application_method": "email"},
    ).json()

    # Generate editable application email draft
    draft_resp = client.post(
        "/api/v1/emails/drafts",
        headers=headers_a,
        json={
            "job_listing_id": job["id"],
            "application_id": app_rec["id"],
            "template_key": "internship_inquiry",
        },
    )
    assert draft_resp.status_code == 201
    draft = draft_resp.json()
    assert draft["recipient_email"] == "careers@orbit.example.com"
    assert draft["attachment_filename"] == "resume.txt"
    assert draft["status"] == "local_draft"
    assert "mailto:careers%40orbit.example.com" in draft["mailto_url"] or "mailto:careers@orbit.example.com" in draft["mailto_url"]

    # Edit draft
    edit_resp = client.patch(
        f"/api/v1/emails/drafts/{draft['id']}",
        headers=headers_a,
        json={"subject": "Edited Subject: Backend Intern"},
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["subject"] == "Edited Subject: Backend Intern"

    # Cross-user isolation
    assert client.get("/api/v1/emails/drafts", headers=headers_b).json() == []
    assert (
        client.patch(
            f"/api/v1/emails/drafts/{draft['id']}",
            headers=headers_b,
            json={"subject": "Hijack"},
        ).status_code
        == 404
    )

    # Connect Gmail with mocked OAuth
    settings = get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    auth_url = client.get("/api/v1/integrations/gmail/authorize", headers=headers_a).json()[
        "authorization_url"
    ]
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    def gmail_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(200, json={"access_token": "tok-1", "expires_in": 3600})
        if "gmail/v1/users/me/profile" in url:
            return httpx.Response(200, json={"emailAddress": "sender@gmail.com"})
        if url.endswith("/drafts"):
            return httpx.Response(200, json={"id": "gd-12345"})
        if url.endswith("/messages/send"):
            return httpx.Response(200, json={"id": "msg-999", "threadId": "thr-777"})
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(gmail_handler))
    complete_gmail_oauth_callback(db_session, code="c", state=state, client=mock_http)

    # Create Gmail draft -> status MUST be 'gmail_draft', NEVER 'sent'
    gm_draft = push_draft_to_gmail(
        db_session,
        user_id=user_id,
        draft_id=draft["id"],
        client=mock_http,
    )
    assert gm_draft.status == "gmail_draft"
    assert gm_draft.gmail_draft_id == "gd-12345"
    assert gm_draft.sent_at is None

    # Sending without approval must fail
    unapproved = client.post(
        f"/api/v1/emails/drafts/{draft['id']}/send",
        headers=headers_a,
        json={"user_approved_send": False},
    )
    assert unapproved.status_code == 422

    # Approved send records message_id and marks linked Application as submitted!
    sent = send_draft(
        db_session,
        user_id=user_id,
        draft_id=draft["id"],
        payload=EmailDraftSendRequest(user_approved_send=True),
        client=mock_http,
    )
    assert sent.status == "sent"
    assert sent.gmail_message_id == "msg-999"

    updated_app = client.get(f"/api/v1/applications/{app_rec['id']}", headers=headers_a).json()
    assert updated_app["status"] == "submitted"
    assert updated_app["submission_confirmation_id"] == "msg-999"
