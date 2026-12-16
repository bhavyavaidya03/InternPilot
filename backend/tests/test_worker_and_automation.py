from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import ensure_utc, utc_now
from app.models.application import Application
from app.models.automation import BackgroundTask, Notification
from app.schemas.automation import BackgroundTaskCreateRequest
from app.services.automation_service import (
    enqueue_task,
    recover_stale_tasks,
    run_autonomous_pipeline_for_user,
    run_worker_cycle,
)
from app.services.gmail_service import complete_gmail_oauth_callback


def _register(client: TestClient, email: str) -> tuple[str, dict[str, str]]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Worker User", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    data = reg.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def test_task_retry_backoff_dead_letter_and_recovery(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, headers = _register(client, "dlq@example.com")

    task, created = enqueue_task(
        db_session,
        user_id=user_id,
        payload=BackgroundTaskCreateRequest(
            task_type="discover_jobs",
            payload={"connector": "greenhouse"},
            idempotency_key="dlq-key-1",
            max_attempts=2,
        ),
    )
    assert created is True

    # Idempotent enqueue with same key returns existing task
    task_dup, created_dup = enqueue_task(
        db_session,
        user_id=user_id,
        payload=BackgroundTaskCreateRequest(
            task_type="discover_jobs",
            payload={"connector": "greenhouse"},
            idempotency_key="dlq-key-1",
        ),
    )
    assert created_dup is False
    assert task_dup.id == task.id

    def failing_handler(_db: Session, _task: BackgroundTask) -> dict[str, str]:
        raise RuntimeError("Upstream API 503")

    # Attempt 1 -> retry_scheduled
    processed1 = run_worker_cycle(
        db_session,
        worker_id="w-test-1",
        handlers={"discover_jobs": failing_handler},
    )
    assert processed1 == 1
    db_session.refresh(task)
    assert task.status == "retry_scheduled"
    assert task.attempts == 1
    assert ensure_utc(task.run_after) > utc_now()

    # Make retry due immediately -> Attempt 2 -> dead_letter + notification
    task.run_after = utc_now() - timedelta(seconds=1)
    db_session.commit()

    processed2 = run_worker_cycle(
        db_session,
        worker_id="w-test-1",
        handlers={"discover_jobs": failing_handler},
    )
    assert processed2 == 1
    db_session.refresh(task)
    assert task.status == "dead_letter"
    assert task.attempts == 2

    notifs = client.get("/api/v1/notifications?unread_only=true", headers=headers).json()
    assert any(n["kind"] == "task_failed" for n in notifs)

    # Manual retry re-queues cleanly
    retry_resp = client.post(f"/api/v1/automation/tasks/{task.id}/retry", headers=headers)
    assert retry_resp.status_code == 200
    assert retry_resp.json()["status"] == "queued"

    # Stale lock recovery simulates crashed worker leaving task 'running'
    row = db_session.scalar(select(BackgroundTask).where(BackgroundTask.id == task.id))
    assert row is not None
    row.status = "running"
    row.locked_by = "crashed-worker"
    row.locked_at = utc_now() - timedelta(minutes=10)
    row.attempts = 1
    db_session.commit()

    assert recover_stale_tasks(db_session, stale_seconds=60) == 1
    db_session.refresh(row)
    assert row.status == "retry_scheduled"
    assert row.locked_by is None


def test_pause_switch_approval_mode_and_worker_restart_idempotency(
    client: TestClient,
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user_id, headers = _register(client, "auto@example.com")

    client.put(
        "/api/v1/profile",
        headers=headers,
        json={"headline": "Backend Intern", "skills": ["Python", "FastAPI", "PostgreSQL"]},
    )
    client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "preferred_roles": ["Backend Intern"],
            "work_modes": ["remote"],
            "employment_types": ["internship"],
            "excluded_companies": ["BadCo"],
            "automation_mode": "approval",
            "autonomous_enabled": False,
        },
    )
    client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("cv.txt", b"Skills: Python, FastAPI, PostgreSQL", "text/plain")},
    )
    comp = client.post(
        "/api/v1/companies",
        headers=headers,
        json={"name": "GoodTech", "website_url": "https://goodtech.example.com"},
    ).json()
    client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": comp["id"],
            "email": "careers@goodtech.example.com",
            "source_url": "https://goodtech.example.com/careers",
            "verification_status": "verified_official",
        },
    )

    # 1. Eligible verified job
    client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "title": "Backend Intern",
            "company_name": "GoodTech",
            "location": "Remote",
            "work_mode": "remote",
            "employment_type": "internship",
            "application_method": "email",
            "original_url": "https://goodtech.example.com/jobs/1",
            "description": "Required: Python, FastAPI, PostgreSQL",
        },
    )
    # 2. High-risk scam job (must NEVER be auto-prepared or auto-submitted!)
    client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "title": "Backend Intern",
            "company_name": "ScamCo",
            "location": "Remote",
            "work_mode": "remote",
            "employment_type": "internship",
            "description": "Python FastAPI. Pay registration fee now.",
        },
    )

    # Pause blocks pipeline execution
    client.post("/api/v1/automation/pause", headers=headers)
    paused_res = run_autonomous_pipeline_for_user(db_session, user_id=user_id)
    assert paused_res["skipped"] is True

    # Resume -> approval mode prepares ONLY GoodTech and sends notification, 0 submitted
    client.post("/api/v1/automation/resume", headers=headers)
    res1 = run_autonomous_pipeline_for_user(db_session, user_id=user_id)
    assert res1["prepared"] == 1
    assert res1["submitted"] == 0

    # Re-running (simulating worker restart) creates ZERO duplicate applications
    res2 = run_autonomous_pipeline_for_user(db_session, user_id=user_id)
    assert res2["prepared"] == 0
    total_apps = db_session.scalar(
        select(func.count(Application.id)).where(Application.user_id == user_id)
    )
    assert total_apps == 1

    # Enable autonomous mode + connect Gmail -> submits GoodTech once via verified official email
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
            return httpx.Response(200, json={"emailAddress": "auto@gmail.com"})
        if url.endswith("/messages/send"):
            return httpx.Response(200, json={"id": "auto-msg-1", "threadId": "auto-thr-1"})
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(gmail_handler))
    complete_gmail_oauth_callback(db_session, code="c", state=state, client=mock_http)

    client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "preferred_roles": ["Backend Intern"],
            "work_modes": ["remote"],
            "employment_types": ["internship"],
            "automation_mode": "autonomous",
            "autonomous_enabled": True,
            "require_approval_before_send": False,
            "min_match_score_for_auto": 60,
        },
    )

    auto1 = run_autonomous_pipeline_for_user(db_session, user_id=user_id, gmail_client=mock_http)
    assert auto1["submitted"] == 1

    # Restart / second run does not re-submit
    auto2 = run_autonomous_pipeline_for_user(db_session, user_id=user_id, gmail_client=mock_http)
    assert auto2["submitted"] == 0

    status_data = client.get("/api/v1/automation/status", headers=headers).json()
    assert status_data["automation_mode"] == "autonomous"
    assert status_data["unread_notifications"] >= 1
