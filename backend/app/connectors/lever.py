from datetime import UTC, datetime

import httpx

from app.connectors.base import (
    NormalizedJobRecord,
    extract_qualifications,
    infer_employment_type,
    infer_work_mode,
    strip_html_to_text,
)

LEVER_POSTINGS_URL = "https://api.lever.co/v0/postings/{company_slug}"


def fetch_lever_jobs(
    company_slug: str,
    *,
    company_name: str | None = None,
    limit: int = 25,
    client: httpx.Client | None = None,
) -> list[NormalizedJobRecord]:
    """Fetch public job listings from a company's official Lever Postings API."""
    slug = company_slug.strip().lower()
    url = LEVER_POSTINGS_URL.format(company_slug=slug)
    own_client = client is None
    http = client or httpx.Client(timeout=15.0, headers={"User-Agent": "InternPilot/0.1"})
    try:
        resp = http.get(url, params={"mode": "json"})
        resp.raise_for_status()
        jobs_raw = resp.json()
    finally:
        if own_client:
            http.close()

    if not isinstance(jobs_raw, list):
        return []

    records: list[NormalizedJobRecord] = []
    resolved_company = (company_name or slug.replace("-", " ").title()).strip()

    for item in jobs_raw[:limit]:
        title = (item.get("text") or "").strip()
        if not title:
            continue
        categories = item.get("categories") or {}
        loc = (categories.get("location") or "").strip() or None
        desc_plain = (item.get("descriptionPlain") or "").strip()
        if not desc_plain:
            desc_plain = strip_html_to_text(item.get("description") or "")

        lists_text = "\n".join(
            f"{sec.get('text', '')}\n{strip_html_to_text(sec.get('content', ''))}"
            for sec in (item.get("lists") or [])
        )
        full_desc = "\n\n".join(part for part in (desc_plain, lists_text) if part)
        req_quals, pref_quals = extract_qualifications(full_desc)

        created_ms = item.get("createdAt")
        posted_at = (
            datetime.fromtimestamp(created_ms / 1000, tz=UTC)
            if isinstance(created_ms, (int, float))
            else None
        )
        hosted_url = item.get("hostedUrl")
        apply_url = item.get("applyUrl") or hosted_url

        workplace_type = (item.get("workplaceType") or "").lower()
        work_mode = (
            workplace_type
            if workplace_type in {"remote", "hybrid", "onsite"}
            else infer_work_mode(loc, full_desc)
        )

        commitment = (categories.get("commitment") or "").lower()
        emp_type = infer_employment_type(f"{title} {commitment}", full_desc)

        records.append(
            NormalizedJobRecord(
                title=title,
                company_name=resolved_company,
                description=full_desc,
                source_platform="lever",
                external_job_id=str(item.get("id")),
                original_url=hosted_url,
                application_url=apply_url,
                application_method="company_portal",
                location=loc,
                work_mode=work_mode,
                employment_type=emp_type,
                required_qualifications=req_quals,
                preferred_qualifications=pref_quals,
                posted_at=posted_at,
                raw_payload={"id": item.get("id"), "hostedUrl": hosted_url},
            )
        )
    return records
