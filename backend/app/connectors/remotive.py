from datetime import UTC, datetime

import httpx

from app.connectors.base import (
    NormalizedJobRecord,
    extract_qualifications,
    infer_employment_type,
    strip_html_to_text,
)

REMOTIVE_API_URL = "https://remotive.com/api/remote-jobs"


def fetch_remotive_jobs(
    *,
    search: str | None = None,
    category: str | None = None,
    limit: int = 25,
    client: httpx.Client | None = None,
) -> list[NormalizedJobRecord]:
    """Fetch public remote job listings from Remotive's official API."""
    params: dict[str, str | int] = {"limit": limit}
    if search:
        params["search"] = search.strip()
    if category:
        params["category"] = category.strip()

    own_client = client is None
    http = client or httpx.Client(timeout=15.0, headers={"User-Agent": "InternPilot/0.1"})
    try:
        resp = http.get(REMOTIVE_API_URL, params=params)
        resp.raise_for_status()
        payload = resp.json()
    finally:
        if own_client:
            http.close()

    jobs_raw = payload.get("jobs") or []
    records: list[NormalizedJobRecord] = []

    for item in jobs_raw[:limit]:
        title = (item.get("title") or "").strip()
        company = (item.get("company_name") or "").strip()
        if not title or not company:
            continue

        desc_text = strip_html_to_text(item.get("description") or "")
        req_quals, pref_quals = extract_qualifications(desc_text)
        loc = (item.get("candidate_required_location") or "Remote").strip()
        pub_raw = item.get("publication_date")
        posted_at = None
        if isinstance(pub_raw, str):
            try:
                posted_at = datetime.fromisoformat(pub_raw.replace("Z", "+00:00"))
                if posted_at.tzinfo is None:
                    posted_at = posted_at.replace(tzinfo=UTC)
            except ValueError:
                posted_at = None

        job_type_raw = (item.get("job_type") or "").lower().replace("-", "_")
        emp_type = (
            job_type_raw
            if job_type_raw in {"full_time", "part_time", "internship", "contract"}
            else infer_employment_type(title, desc_text)
        )

        listing_url = item.get("url")
        records.append(
            NormalizedJobRecord(
                title=title,
                company_name=company,
                description=desc_text,
                source_platform="remotive",
                external_job_id=str(item.get("id")),
                original_url=listing_url,
                application_url=listing_url,
                application_method="company_portal",
                location=loc,
                work_mode="remote",
                employment_type=emp_type,
                required_qualifications=req_quals,
                preferred_qualifications=pref_quals,
                salary_text=(item.get("salary") or "").strip() or None,
                posted_at=posted_at,
                raw_payload={"id": item.get("id"), "url": listing_url},
            )
        )
    return records
