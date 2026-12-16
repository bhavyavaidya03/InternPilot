from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings


def test_onboarding_adaptation_data_export_and_account_deletion(client: TestClient) -> None:
    reg = client.post(
        "/api/v1/auth/register",
        json={
            "email": "e2e@example.com",
            "full_name": "E2E Candidate",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Initial onboarding state (0% complete, fresher tip)
    g0 = client.get("/api/v1/onboarding/guidance", headers=headers).json()
    assert g0["completion_percent"] == 0
    assert "Fresher Roadmap" in g0["tailored_tip"]
    assert len(g0["topics"]) == 5

    # Complete profile (mid-level), preferences, resume, job, evaluate, prepare, submit, task
    client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "headline": "Backend Developer",
            "experience_level": "mid",
            "skills": ["Python", "SQL", "Docker"],
        },
    )
    client.put(
        "/api/v1/preferences",
        headers=headers,
        json={"preferred_roles": ["Backend Developer"]},
    )
    client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("cv.txt", b"Skills: Python, SQL, Docker", "text/plain")},
    )
    job = client.post(
        "/api/v1/jobs/import",
        headers=headers,
        json={
            "title": "Backend Developer",
            "company_name": "E2E Corp",
            "description": "Python SQL Docker",
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/evaluate", headers=headers)
    app_rec = client.post(
        "/api/v1/applications/prepare",
        headers=headers,
        json={"job_listing_id": job["id"]},
    ).json()
    client.post(
        f"/api/v1/applications/{app_rec['id']}/submit",
        headers=headers,
        json={"idempotency_key": "e2e-sub-1", "manual_confirmed": True},
    )
    client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"title": "Prepare architecture notes", "priority": "high"},
    )

    # Adapted guidance reflects progress and mid-level profile
    g1 = client.get("/api/v1/onboarding/guidance", headers=headers).json()
    assert g1["completion_percent"] >= 80
    assert "Experienced Candidate Roadmap" in g1["tailored_tip"]

    # Export data contains records and NO sensitive hashes/tokens
    export = client.get("/api/v1/account/export", headers=headers).json()
    assert export["exported_for_user"]["email"] == "e2e@example.com"
    assert "hashed_password" not in export["exported_for_user"]
    assert len(export["resumes"]) == 1
    assert "stored_filename" not in export["resumes"][0]
    assert len(export["applications"]) == 1
    assert len(export["tasks"]) == 1

    # Verify uploaded file directory exists on disk before deletion
    user_upload_dir = Path(get_settings().UPLOAD_DIR).resolve() / user_id
    assert user_upload_dir.exists()

    # Deletion requires confirm_delete=True and valid password
    bad_del = client.request(
        "DELETE",
        "/api/v1/account",
        headers=headers,
        json={"password": "WrongPassword!", "confirm_delete": True},
    )
    assert bad_del.status_code == 403

    ok_del = client.request(
        "DELETE",
        "/api/v1/account",
        headers=headers,
        json={"password": "StrongPassword123!", "confirm_delete": True},
    )
    assert ok_del.status_code == 204
    assert not user_upload_dir.exists()

    # Subsequent calls with deleted user's JWT are rejected
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
