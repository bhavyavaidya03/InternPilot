from datetime import UTC, datetime

import httpx

from app.connectors.base import (
    NormalizedJobRecord,
    extract_qualifications,
    infer_employment_type,
    infer_work_mode,
    strip_html_to_text,
)

GREENHOUSE_BOARD_URL = "https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs"


def fetch_greenhouse_jobs(
    board_token: str,
    *,
    company_name: str | None = None,
    limit: int = 25,
    client: httpx.Client | None = None,
) -> list[NormalizedJobRecord]:
    """Fetch public job listings from a company's official Greenhouse board API."""
    token = board_token.strip().lower()
    url = GREENHOUSE_BOARD_URL.format(board_token=token)
    own_client = client is None
    http = client or httpx.Client(timeout=15.0, headers={"User-Agent": "InternPilot/0.1"})
    try:
        resp = http.get(url, params={"content": "true"})
        resp.raise_for_status()
        payload = resp.json()
    finally:
        if own_client:
            http.close()

    jobs_raw = payload.get("jobs") or []
    records: list[NormalizedJobRecord] = []
    resolved_company = (company_name or token.replace("-", " ").title()).strip()

    for item in jobs_raw[:limit]:
        title = (item.get("title") or "").strip()
        if not title:
            continue
        loc = ((item.get("location") or {}).get("name") or "").strip() or None
        desc_text = strip_html_to_text(item.get("content") or "")
        req_quals, pref_quals = extract_qualifications(desc_text)
        updated_raw = item.get("updated_at")
        posted_at = None
        if isinstance(updated_raw, str):
            try:
                posted_at = datetime.fromisoformat(updated_raw.replace("Z", "+00:00")).astimezone(UTC)
            except ValueError:
                posted_at = None

        abs_url = item.get("absolute_url")
        records.append(
            NormalizedJobRecord(
                title=title,
                company_name=resolved_company,
                description=desc_text,
                source_platform="greenhouse",
                external_job_id=str(item.get("id")),
                original_url=abs_url,
                application_url=abs_url,
                application_method="company_portal",
                location=loc,
                work_mode=infer_work_mode(loc, desc_text),
                employment_type=infer_employment_type(title, desc_text),
                required_qualifications=req_quals,
                preferred_qualifications=pref_quals,
                posted_at=posted_at,
                raw_payload={"id": item.get("id"), "absolute_url": abs_url},
            )
        )
    return records
