from datetime import UTC, datetime, timedelta

import httpx
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.connectors.greenhouse import fetch_greenhouse_jobs
from app.connectors.lever import fetch_lever_jobs
from app.connectors.remotive import fetch_remotive_jobs
from app.schemas.jobs import ConnectorDiscoveryRequest
from app.services.directory_service import discover_contacts_from_website
from app.services.job_discovery_service import (
    get_job_detail_for_user,
    refresh_job_freshness,
    run_connector_discovery,
)


def _register_and_headers(client: TestClient, email: str) -> tuple[str, dict[str, str]]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": "Discovery User", "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    data = resp.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def test_connectors_normalization_with_mock_http() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if "boards-api.greenhouse.io" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 101,
                            "title": "Software Engineering Intern",
                            "location": {"name": "Remote - India"},
                            "absolute_url": "https://boards.greenhouse.io/acme/jobs/101?utm_source=test",
                            "updated_at": "2026-12-10T10:00:00Z",
                            "content": "<h3>Required</h3><ul><li>Python</li><li>SQL</li></ul><h3>Preferred</h3><ul><li>Docker</li></ul>",
                        }
                    ]
                },
            )
        if "api.lever.co" in str(request.url):
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "lev-202",
                        "text": "Product Analyst",
                        "categories": {"location": "Bengaluru", "commitment": "Full-time"},
                        "workplaceType": "hybrid",
                        "hostedUrl": "https://jobs.lever.co/beta/lev-202",
                        "applyUrl": "https://jobs.lever.co/beta/lev-202/apply",
                        "createdAt": 1765360000000,
                        "descriptionPlain": "Analyze product metrics.",
                    }
                ],
            )
        if "remotive.com" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 303,
                            "title": "Junior QA Engineer",
                            "company_name": "Gamma Labs",
                            "candidate_required_location": "Worldwide",
                            "job_type": "full_time",
                            "salary": "$45k - $60k",
                            "publication_date": "2026-12-12T08:00:00",
                            "url": "https://remotive.com/remote-jobs/qa/303",
                            "description": "<p>Write automated tests.</p>",
                        }
                    ]
                },
            )
        return httpx.Response(404)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    gh = fetch_greenhouse_jobs("acme", company_name="Acme Corp", client=client)
    assert len(gh) == 1
    assert gh[0].work_mode == "remote"
    assert gh[0].employment_type == "internship"
    assert "Python" in gh[0].required_qualifications
    assert "Docker" in gh[0].preferred_qualifications

    lv = fetch_lever_jobs("beta", company_name="Beta Inc", client=client)
    assert len(lv) == 1
    assert lv[0].work_mode == "hybrid"
    assert lv[0].employment_type == "full_time"

    rm = fetch_remotive_jobs(search="QA", client=client)
    assert len(rm) == 1
    assert rm[0].salary_text == "$45k - $60k"


def test_cross_source_deduplication_and_freshness(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, headers_a = _register_and_headers(client, "dedup@example.com")
    _, headers_b = _register_and_headers(client, "other@example.com")

    # 1. Import via manual entry
    r1 = client.post(
        "/api/v1/jobs/import",
        headers=headers_a,
        json={
            "title": "Software Engineering Intern",
            "company_name": "Acme Corp, Inc.",
            "location": "Remote",
            "description": "Build backend APIs with Python and FastAPI.",
            "original_url": "https://boards.greenhouse.io/acme/jobs/101?utm_source=newsletter",
        },
    )
    assert r1.status_code == 201
    job_id = r1.json()["id"]

    # 2. Re-discover the exact same role via Greenhouse connector -> deduplicates cleanly!
    def gh_handler(request: httpx.Request) -> httpx.Response:
        if "robots.txt" in str(request.url):
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if "boards-api.greenhouse.io" in str(request.url):
            return httpx.Response(
                200,
                json={
                    "jobs": [
                        {
                            "id": 101,
                            "title": "Software Engineering Intern",
                            "location": {"name": "Remote"},
                            "absolute_url": "https://boards.greenhouse.io/acme/jobs/101?gh_src=board",
                            "content": "<p>Build backend APIs with Python, FastAPI, and PostgreSQL.</p>",
                        }
                    ]
                },
            )
        if "boards.greenhouse.io/acme/jobs/101" in str(request.url):
            return httpx.Response(404)
        return httpx.Response(404)

    mock_http = httpx.Client(transport=httpx.MockTransport(gh_handler))
    fetched, created, dedup, jobs = run_connector_discovery(
        db_session,
        user_id=user_id,
        payload=ConnectorDiscoveryRequest(connector="greenhouse", target="acme", company_name="Acme Corp"),
        client=mock_http,
    )
    assert fetched == 1
    assert created == 0
    assert dedup == 1
    assert jobs[0].id == job_id

    _, sources = get_job_detail_for_user(db_session, user_id=user_id, job_id=job_id)
    assert len(sources) == 2

    # 3. Freshness check detects 404 -> closed
    refreshed = refresh_job_freshness(
        db_session,
        user_id=user_id,
        job_id=job_id,
        check_remote_url=True,
        client=mock_http,
    )
    assert refreshed.freshness_status == "closed"
    assert refreshed.processing_status == "closed"

    # 4. Expired deadline check
    past_deadline = (datetime.now(UTC) - timedelta(days=2)).isoformat()
    r_exp = client.post(
        "/api/v1/jobs/import",
        headers=headers_a,
        json={
            "title": "Data Analyst Intern",
            "company_name": "Delta Co",
            "location": "Pune",
            "deadline_at": past_deadline,
        },
    )
    assert r_exp.status_code == 201
    assert r_exp.json()["freshness_status"] == "expired"

    # 5. Tenant isolation
    assert client.get("/api/v1/jobs", headers=headers_b).json() == []
    assert client.get(f"/api/v1/jobs/{job_id}", headers=headers_b).status_code == 404


def test_directory_contacts_and_honest_website_discovery(
    client: TestClient,
    db_session: Session,
) -> None:
    user_id, headers = _register_and_headers(client, "hr@example.com")

    comp_resp = client.post(
        "/api/v1/companies",
        headers=headers,
        json={
            "name": "Acme Robotics",
            "website_url": "https://acmerobotics.example.com",
            "careers_url": "https://acmerobotics.example.com/careers",
            "industry": "Robotics",
        },
    )
    assert comp_resp.status_code == 201
    company_id = comp_resp.json()["id"]

    # Verified official contact without source_url must be rejected
    bad_contact = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": company_id,
            "email": "talent@acmerobotics.example.com",
            "verification_status": "verified_official",
        },
    )
    assert bad_contact.status_code == 422

    # Valid contact + duplicate prevention
    good_contact = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": company_id,
            "full_name": "Priya Nair",
            "role_title": "Campus Recruiter",
            "email": "priya@acmerobotics.example.com",
            "source_url": "https://acmerobotics.example.com/careers",
            "verification_status": "verified_official",
        },
    )
    assert good_contact.status_code == 201
    dup_contact = client.post(
        "/api/v1/contacts",
        headers=headers,
        json={
            "company_id": company_id,
            "email": "PRIYA@acmerobotics.example.com",
            "source_url": "https://acmerobotics.example.com/careers",
            "verification_status": "verified_official",
        },
    )
    assert dup_contact.status_code == 409

    # Automated contact discovery from official pages
    def site_handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/robots.txt"):
            return httpx.Response(200, text="User-agent: *\nAllow: /")
        if url.endswith("/careers"):
            return httpx.Response(
                200,
                headers={"content-type": "text/html"},
                text=(
                    "<html><body>"
                    "<a href='mailto:careers@acmerobotics.example.com'>Email Careers</a>"
                    "<p>Ignore noreply@acmerobotics.example.com</p>"
                    "<p>External agency: hr-agency@gmail.com</p>"
                    "</body></html>"
                ),
            )
        return httpx.Response(200, headers={"content-type": "text/html"}, text="<html></html>")

    mock_http = httpx.Client(transport=httpx.MockTransport(site_handler))
    checked, found, msg = discover_contacts_from_website(
        db_session,
        user_id=user_id,
        company_id=company_id,
        client=mock_http,
    )
    assert len(checked) >= 1
    by_email = {c.normalized_email: c for c in found}
    assert "careers@acmerobotics.example.com" in by_email
    assert by_email["careers@acmerobotics.example.com"].verification_status == "verified_official"
    assert "hr-agency@gmail.com" in by_email
    assert by_email["hr-agency@gmail.com"].verification_status == "public_unverified"
    assert "noreply@acmerobotics.example.com" not in by_email
    assert "Discovered" in msg
