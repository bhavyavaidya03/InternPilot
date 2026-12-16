from fastapi.testclient import TestClient


def _register_user(client: TestClient, email: str) -> dict[str, str]:
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Tracker User", "password": "StrongPassword123!"},
    )
    assert reg.status_code == 201
    return {"Authorization": f"Bearer {reg.json()['access_token']}"}


def test_application_prepare_evidence_idempotency_and_lifecycle(client: TestClient) -> None:
    headers_a = _register_user(client, "appuser@example.com")
    headers_b = _register_user(client, "otherapp@example.com")

    client.put(
        "/api/v1/profile",
        headers=headers_a,
        json={"headline": "Software Engineer Intern", "skills": ["Python", "SQL"]},
    )

    # Create a clean job
    job = client.post(
        "/api/v1/jobs/import",
        headers=headers_a,
        json={
            "title": "Software Engineer Intern",
            "company_name": "CleanTech",
            "location": "Remote",
            "original_url": "https://cleantech.example.com/jobs/1",
            "application_url": "https://cleantech.example.com/apply/1",
            "description": "Required: Python, SQL",
        },
    ).json()

    # 1. Prepare BEFORE uploading resume -> missing_fields flags 'resume'
    prep1 = client.post(
        "/api/v1/applications/prepare",
        headers=headers_a,
        json={"job_listing_id": job["id"]},
    )
    assert prep1.status_code == 201
    app_id = prep1.json()["id"]
    assert "resume" in prep1.json()["prepared_payload"]["missing_fields"]
    assert prep1.json()["status"] == "application_prepared"

    # Cannot submit while mandatory fields are missing
    bad_submit = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers=headers_a,
        json={"idempotency_key": "try-missing-1", "manual_confirmed": True},
    )
    assert bad_submit.status_code == 422

    # 2. Upload resume & re-prepare -> ready (awaiting_approval)
    client.post(
        "/api/v1/resumes",
        headers=headers_a,
        files={"file": ("cv.txt", b"Skills: Python, SQL, Git", "text/plain")},
    )
    prep2 = client.post(
        "/api/v1/applications/prepare",
        headers=headers_a,
        json={"job_listing_id": job["id"]},
    )
    assert prep2.status_code == 201
    assert prep2.json()["prepared_payload"]["missing_fields"] == []
    assert prep2.json()["status"] == "awaiting_approval"

    # 3. Submission without evidence or manual confirmation is rejected
    no_ev = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers=headers_a,
        json={"idempotency_key": "no-evidence-1", "outcome": "submitted"},
    )
    assert no_ev.status_code == 422

    # 4. Record transient failure accurately
    fail_resp = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers=headers_a,
        json={
            "idempotency_key": "attempt-fail-1",
            "outcome": "failed",
            "error_message": "Portal timeout 504",
        },
    )
    assert fail_resp.status_code == 200
    assert fail_resp.json()["status"] == "submission_failed"

    # 5. Confirmed submission with confirmation_id
    ok_resp = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers=headers_a,
        json={
            "idempotency_key": "attempt-ok-1",
            "outcome": "submitted",
            "confirmation_id": "GH-CONF-9981",
            "evidence": {"portal": "greenhouse"},
        },
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "submitted"
    assert ok_resp.json()["status_confidence"] == "confirmed"
    assert ok_resp.json()["follow_up_eligible"] is True

    # 6. Idempotent replay with same key does not error or duplicate attempt; new key blocked
    replay = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers=headers_a,
        json={
            "idempotency_key": "attempt-ok-1",
            "outcome": "submitted",
            "confirmation_id": "GH-CONF-9981",
        },
    )
    assert replay.status_code == 200

    dup_attempt = client.post(
        f"/api/v1/applications/{app_id}/submit",
        headers=headers_a,
        json={
            "idempotency_key": "attempt-dup-2",
            "outcome": "submitted",
            "confirmation_id": "GH-CONF-9982",
        },
    )
    assert dup_attempt.status_code == 422

    # 7. Valid transition + terminal state check
    interview = client.post(
        f"/api/v1/applications/{app_id}/status",
        headers=headers_a,
        json={
            "status": "assessment_or_interview",
            "confidence": "confirmed",
            "reason": "Technical screen invite email received",
        },
    )
    assert interview.status_code == 200
    assert interview.json()["follow_up_eligible"] is False

    rejected = client.post(
        f"/api/v1/applications/{app_id}/status",
        headers=headers_a,
        json={"status": "rejected", "confidence": "confirmed"},
    )
    assert rejected.status_code == 200

    # Cannot transition out of terminal state
    invalid_after_reject = client.post(
        f"/api/v1/applications/{app_id}/status",
        headers=headers_a,
        json={"status": "under_review", "confidence": "user_reported"},
    )
    assert invalid_after_reject.status_code == 422

    # 8. Detail history & stats & tenant isolation
    detail = client.get(f"/api/v1/applications/{app_id}", headers=headers_a).json()
    assert len(detail["attempts"]) == 2
    assert len(detail["history"]) >= 4

    stats = client.get("/api/v1/applications/stats", headers=headers_a).json()
    assert stats["total_applications"] == 1
    assert stats["rejections"] == 1

    assert client.get("/api/v1/applications", headers=headers_b).json() == []
    assert client.get(f"/api/v1/applications/{app_id}", headers=headers_b).status_code == 404


def test_high_risk_job_cannot_be_prepared(client: TestClient) -> None:
    headers = _register_user(client, "blockhighrisk@example.com")
    job = client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "title": "Intern",
            "company_name": "FeeScam",
            "description": "Pay a registration fee upfront.",
        },
    ).json()

    client.post(f"/api/v1/jobs/{job['id']}/evaluate", headers=headers)
    prep = client.post(
        "/api/v1/applications/prepare",
        headers=headers,
        json={"job_listing_id": job["id"]},
    )
    assert prep.status_code == 422
