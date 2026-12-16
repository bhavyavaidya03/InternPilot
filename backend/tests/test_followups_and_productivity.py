from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import utc_now
from app.models.productivity import FollowUp
from app.models.user import User
from app.services.followup_service import send_followup
from app.services.gmail_service import complete_gmail_oauth_callback


def _register(client: TestClient, email: str) -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Prod User", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    data = reg.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def test_followup_lifecycle_cancellation_and_no_duplicate_send(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, headers = _register(client, "followup@example.com")

    client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("cv.txt", b"Skills: Python, SQL", "text/plain")},
    )
    comp = client.post(
        "/api/v1/companies",
        headers=headers,
        json={"name": "NovaSoft", "website_url": "https://novasoft.example.com"},
    ).json()
    client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "email": "hr@novasoft.example.com",
            "source_url": "https://novasoft.example.com/careers",
            "verification_status": "verified_official",
        },
    )
    job1 = client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "title": "Data Intern",
            "company_name": "NovaSoft",
            "application_method": "email",
            "description": "Python SQL intern",
        },
    ).json()
    app1 = client.post(
        "/api/v1/applications/prepare",
        headers=headers,
        json={"job_listing_id": job1["id"], "application_method": "email"},
    ).json()
    client.post(
        f"/api/v1/applications/{app1['id']}/submit",
        headers=headers,
        json={
            "idempotency_key": "sub-1",
            "outcome": "submitted",
            "confirmation_id": "CONF-1",
        },
    )

    # Schedule follow-up (and verify idempotent second schedule returns same record)
    fu1 = client.post(
        "/api/v1/follow-ups",
        headers=headers,
        json={"application_id": app1["id"], "interval_days": 5},
    )
    assert fu1.status_code == 201
    fu_id = fu1.json()["id"]

    fu_dup = client.post(
        "/api/v1/follow-ups",
        headers=headers,
        json={"application_id": app1["id"], "interval_days": 5},
    )
    assert fu_dup.json()["id"] == fu_id

    # Make it due and process -> generates personalized draft + notification
    fu_row = db_session.scalar(select(FollowUp).where(FollowUp.id == fu_id))
    assert fu_row is not None
    fu_row.scheduled_for = utc_now() - timedelta(hours=1)
    db_session.commit()

    proc = client.post("/api/v1/follow-ups/process-due", headers=headers).json()
    assert proc["drafted"] == 1

    # Mock Gmail & send follow-up
    settings = get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "csec")
    auth_url = client.get("/api/v1/integrations/gmail/authorize", headers=headers).json()[
        "authorization_url"
    ]
    state = parse_qs(urlparse(auth_url).query)["state"][0]

    def gmail_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if "oauth2.googleapis.com/token" in url:
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        if "gmail/v1/users/me/profile" in url:
            return httpx.Response(200, json={"emailAddress": "fu@gmail.com"})
        if url.endswith("/messages/send"):
            return httpx.Response(200, json={"id": "fu-msg-1", "threadId": "fu-thr-1"})
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(gmail_handler))
    complete_gmail_oauth_callback(db_session, code="c", state=state, client=mock_http)

    user_obj = db_session.scalar(select(User).where(User.id == user_id))
    assert user_obj is not None
    sent_fu = send_followup(
        db_session,
        user=user_obj,
        followup_id=fu_id,
        user_approved_send=True,
        gmail_client=mock_http,
    )
    assert sent_fu.status == "sent"

    # Re-sending same follow-up must fail
    dup_send = client.post(
        f"/api/v1/follow-ups/{fu_id}/send",
        headers=headers,
        json={"user_approved_send": True},
    )
    assert dup_send.status_code == 422

    # Schedule a 2nd follow-up, then record an interview -> must auto-cancel follow-up!
    fu2 = client.post(
        "/api/v1/follow-ups",
        headers=headers,
        json={"application_id": app1["id"], "interval_days": 7},
    ).json()
    client.post(
        f"/api/v1/applications/{app1['id']}/status",
        headers=headers,
        json={"status": "assessment_or_interview", "confidence": "confirmed"},
    )
    all_fus = client.get("/api/v1/follow-ups", headers=headers).json()
    fu2_after = [f for f in all_fus if f["id"] == fu2["id"]][0]
    assert fu2_after["status"] == "cancelled"


def test_tasks_ordering_recurrence_reminders_and_strict_focus(client: TestClient) -> None:
    _, headers = _register(client, "focus@example.com")

    # Create dependency task (low priority) and dependent critical task
    t_dep = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Update resume PDF", "priority": "medium"},
    ).json()
    t_blocked = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Submit portal application",
            "priority": "critical",
            "depends_on_task_id": t_dep["id"],
        },
    ).json()
    t_recur = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={
            "title": "Daily job scan",
            "priority": "high",
            "recurrence": "daily",
            "remind_at": (utc_now() - timedelta(minutes=5)).isoformat(),
        },
    ).json()

    # Ordered list puts unblocked tasks before blocked critical task
    ordered = client.get("/api/v1/tasks", headers=headers).json()
    titles = [t["title"] for t in ordered]
    assert titles.index("Daily job scan") < titles.index("Submit portal application")
    blocked_item = [t for t in ordered if t["id"] == t_blocked["id"]][0]
    assert blocked_item["is_blocked"] is True

    # Process due reminders -> creates persistent notification
    rem_res = client.post("/api/v1/tasks/process-reminders", headers=headers).json()
    assert rem_res["reminders_sent"] == 1

    # Completing recurring daily task spawns next occurrence
    client.patch(
        f"/api/v1/tasks/{t_recur['id']}",
        headers=headers,
        json={"status": "completed"},
    )
    after_tasks = client.get("/api/v1/tasks", headers=headers).json()
    daily_tasks = [t for t in after_tasks if t["title"] == "Daily job scan"]
    assert len(daily_tasks) == 2

    # Strict focus session requires deliberate confirmation to exit early
    sess = client.post(
        "/api/v1/focus-sessions/start",
        headers=headers,
        json={"title": "Deep Application Sprint", "planned_minutes": 25, "strict_mode": True},
    )
    assert sess.status_code == 201
    sess_id = sess.json()["id"]

    blocked_stop = client.post(
        f"/api/v1/focus-sessions/{sess_id}/stop",
        headers=headers,
        json={"outcome": "exited_early", "confirm_early_exit": False},
    )
    assert blocked_stop.status_code == 422

    confirmed_stop = client.post(
        f"/api/v1/focus-sessions/{sess_id}/stop",
        headers=headers,
        json={
            "outcome": "exited_early",
            "confirm_early_exit": True,
            "exit_reason": "Urgent call",
        },
    )
    assert confirmed_stop.status_code == 200
    assert confirmed_stop.json()["status"] == "exited_early"

    summary = client.get("/api/v1/productivity/summary", headers=headers).json()
    assert summary["tasks_completed_today"] >= 1
