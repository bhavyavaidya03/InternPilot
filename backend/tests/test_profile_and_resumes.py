import io

from docx import Document
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas


def _register_and_headers(client: TestClient, email: str, full_name: str = "Test User") -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "full_name": full_name, "password": "StrongPassword123!"},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _build_pdf_bytes(text: str) -> bytes:
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf)
    pdf.drawString(72, 720, text)
    pdf.save()
    return buf.getvalue()


def _build_docx_bytes(lines: list[str]) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def test_profile_and_preferences_crud_and_safety_guard(client: TestClient) -> None:
    headers = _register_and_headers(client, "maya@example.com", "Maya Patel")

    # Defaults exist safely in Review Mode
    pref_get = client.get("/api/v1/preferences", headers=headers)
    assert pref_get.status_code == 200
    assert pref_get.json()["automation_mode"] == "review"
    assert pref_get.json()["autonomous_enabled"] is False

    # Update profile (non-fresher, non-AI role supported)
    profile_put = client.put(
        "/api/v1/profile",
        headers=headers,
        json={
            "headline": "Product Designer & Frontend Engineer",
            "location": "Bengaluru, India",
            "experience_level": "mid",
            "graduation_year": 2023,
            "highest_degree": "B.Des",
            "institution": "NID",
            "skills": ["Figma", "TypeScript", "React", "figma"],
            "projects": [
                {
                    "name": "Design System Kit",
                    "description": "Accessible component library",
                    "technologies": ["Figma", "React"],
                }
            ],
            "work_authorization": {
                "country": "India",
                "status": "Citizen",
                "requires_sponsorship": False,
            },
        },
    )
    assert profile_put.status_code == 200
    profile_data = profile_put.json()
    assert profile_data["skills"] == ["Figma", "TypeScript", "React"]
    assert profile_data["experience_level"] == "mid"

    # Reject autonomous mode without explicit autonomous_enabled=True
    bad_pref = client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "preferred_roles": ["Product Designer"],
            "automation_mode": "autonomous",
            "autonomous_enabled": False,
        },
    )
    assert bad_pref.status_code == 422

    # Valid preferences with exclusions
    good_pref = client.put(
        "/api/v1/preferences",
        headers=headers,
        json={
            "preferred_roles": ["Product Designer", "Frontend Engineer"],
            "preferred_industries": ["FinTech", "SaaS"],
            "preferred_locations": ["Bengaluru", "Remote"],
            "work_modes": ["remote", "hybrid"],
            "employment_types": ["full_time"],
            "min_compensation_amount": 1200000,
            "compensation_currency": "INR",
            "compensation_period": "annual",
            "excluded_companies": ["SpamCorp"],
            "excluded_keywords": ["unpaid", "commission only"],
            "automation_mode": "approval",
            "require_approval_before_send": True,
            "autonomous_enabled": False,
            "automation_paused": False,
        },
    )
    assert good_pref.status_code == 200
    assert good_pref.json()["excluded_companies"] == ["SpamCorp"]
    assert good_pref.json()["automation_mode"] == "approval"


def test_resume_upload_parsing_versioning_and_isolation(client: TestClient) -> None:
    user_a = _register_and_headers(client, "usera@example.com", "User A")
    user_b = _register_and_headers(client, "userb@example.com", "User B")

    # 1. TXT resume upload (becomes primary v1)
    txt_content = (
        "Summary\nBackend developer\nSkills\nPython, FastAPI, PostgreSQL, Docker\n"
        "https://github.com/usera-dev\n"
    ).encode("utf-8")
    r1 = client.post(
        "/api/v1/resumes",
        headers=user_a,
        files={"file": ("backend_cv.txt", txt_content, "text/plain")},
        data={"label": "Backend CV"},
    )
    assert r1.status_code == 201
    r1_data = r1.json()
    assert r1_data["version"] == 1
    assert r1_data["is_primary"] is True
    assert set(r1_data["parsed_data"]["skills_detected"]) >= {"Python", "FastAPI", "PostgreSQL", "Docker"}
    assert "PyTorch" not in r1_data["parsed_data"]["skills_detected"]

    # 2. DOCX resume upload (v2, explicitly marked primary)
    docx_bytes = _build_docx_bytes([
        "Experience",
        "Software Intern building React and TypeScript dashboards",
        "Education",
        "B.Tech Computer Science",
    ])
    r2 = client.post(
        "/api/v1/resumes",
        headers=user_a,
        files={
            "file": (
                "frontend.docx",
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        data={"label": "Frontend DOCX", "is_primary": "true"},
    )
    assert r2.status_code == 201
    assert r2.json()["version"] == 2
    assert r2.json()["is_primary"] is True
    assert "React" in r2.json()["parsed_data"]["skills_detected"]

    # 3. PDF resume upload (v3)
    pdf_bytes = _build_pdf_bytes("Skills: SQL, Tableau, Financial Modeling, Excel")
    r3 = client.post(
        "/api/v1/resumes",
        headers=user_a,
        files={"file": ("analyst.pdf", pdf_bytes, "application/pdf")},
    )
    assert r3.status_code == 201
    assert r3.json()["version"] == 3
    assert "Tableau" in r3.json()["parsed_data"]["skills_detected"]

    # 4. Cross-user tenant isolation: User B cannot view, patch, or delete User A's resumes
    list_b = client.get("/api/v1/resumes", headers=user_b)
    assert list_b.status_code == 200
    assert list_b.json() == []

    assert client.get(f"/api/v1/resumes/{r1_data['id']}", headers=user_b).status_code == 404
    assert (
        client.patch(
            f"/api/v1/resumes/{r1_data['id']}",
            headers=user_b,
            json={"label": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/resumes/{r1_data['id']}", headers=user_b).status_code == 404

    # 5. User A can delete primary resume v2 and fallback primary promotes cleanly
    del_resp = client.delete(f"/api/v1/resumes/{r2.json()['id']}", headers=user_a)
    assert del_resp.status_code == 204
    remaining = client.get("/api/v1/resumes", headers=user_a).json()
    assert len(remaining) == 2
    assert any(item["is_primary"] for item in remaining)


def test_resume_upload_rejects_malformed_or_unsupported_files(client: TestClient) -> None:
    headers = _register_and_headers(client, "sec@example.com")

    # Disallowed extension
    bad_ext = client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("payload.html", b"<script>alert(1)</script>", "text/html")},
    )
    assert bad_ext.status_code == 400

    # Fake PDF magic bytes
    fake_pdf = client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("fake.pdf", b"not-actually-a-pdf", "application/pdf")},
    )
    assert fake_pdf.status_code == 400

    # Empty file
    empty_txt = client.post(
        "/api/v1/resumes",
        headers=headers,
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_txt.status_code == 400
