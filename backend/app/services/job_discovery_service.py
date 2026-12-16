from datetime import UTC, datetime

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import (
    NormalizedJobRecord,
    canonicalize_url,
    compute_dedup_fingerprint,
    extract_qualifications,
    hash_url,
    infer_employment_type,
    infer_work_mode,
    is_url_permitted_by_robots,
    strip_html_to_text,
)
from app.connectors.greenhouse import fetch_greenhouse_jobs
from app.connectors.lever import fetch_lever_jobs
from app.connectors.remotive import fetch_remotive_jobs
from app.db.base import utc_now
from app.models.job import JobListing, JobSource
from app.schemas.jobs import ConnectorDiscoveryRequest, ManualJobImportRequest
from app.services.audit_service import record_audit_event
from app.services.directory_service import get_or_create_company


class JobNotFoundError(ValueError):
    """Raised when a job listing does not exist for the current user."""


def upsert_discovered_job(
    db: Session,
    *,
    user_id: str,
    record: NormalizedJobRecord,
) -> tuple[JobListing, bool]:
    """Insert or deduplicate a job listing and attach its JobSource record."""
    now = utc_now()
    fingerprint = compute_dedup_fingerprint(record.company_name, record.title, record.location)
    canonical_url = canonicalize_url(record.original_url)
    url_hash = hash_url(canonical_url)

    # 1. Check exact JobSource match first
    existing_source = db.scalar(
        select(JobSource).where(
            JobSource.user_id == user_id,
            JobSource.source_platform == record.source_platform,
            JobSource.external_job_id == record.external_job_id,
        )
    )
    if existing_source is not None:
        existing_source.last_seen_at = now
        job = db.scalar(
            select(JobListing).where(
                JobListing.id == existing_source.job_listing_id,
                JobListing.user_id == user_id,
            )
        )
        if job is not None:
            job.last_checked_at = now
            if record.description and len(record.description) > len(job.description):
                job.description = record.description
            db.flush()
            return job, False

    # 2. Check cross-platform duplicate by fingerprint or canonical URL hash
    job = db.scalar(
        select(JobListing).where(
            JobListing.user_id == user_id,
            JobListing.dedup_fingerprint == fingerprint,
        )
    )
    if job is None and url_hash:
        job = db.scalar(
            select(JobListing).where(
                JobListing.user_id == user_id,
                JobListing.canonical_url_hash == url_hash,
            )
        )

    created = False
    if job is None:
        company, _ = get_or_create_company(
            db,
            user_id=user_id,
            name=record.company_name,
            website_url=record.company_website,
        )
        job = JobListing(
            user_id=user_id,
            company_id=company.id,
            title=record.title.strip()[:255],
            company_name=company.name,
            description=record.description,
            source_platform=record.source_platform,
            original_url=canonical_url,
            application_url=canonicalize_url(record.application_url) or canonical_url,
            application_method=record.application_method,
            location=record.location,
            work_mode=record.work_mode,
            employment_type=record.employment_type,
            required_qualifications=record.required_qualifications,
            preferred_qualifications=record.preferred_qualifications,
            salary_text=record.salary_text,
            salary_min=record.salary_min,
            salary_max=record.salary_max,
            salary_currency=record.salary_currency,
            posted_at=record.posted_at,
            discovered_at=now,
            deadline_at=record.deadline_at,
            last_checked_at=now,
            dedup_fingerprint=fingerprint,
            canonical_url_hash=url_hash,
            freshness_status=(
                "expired"
                if record.deadline_at and record.deadline_at < now
                else "active"
            ),
            verification_status="pending",
            processing_status="discovered",
        )
        db.add(job)
        db.flush()
        created = True
    else:
        job.last_checked_at = now
        if not job.application_url and record.application_url:
            job.application_url = canonicalize_url(record.application_url)

    if existing_source is None:
        source = JobSource(
            user_id=user_id,
            job_listing_id=job.id,
            source_platform=record.source_platform,
            external_job_id=record.external_job_id,
            listing_url=canonical_url,
            raw_payload=record.raw_payload,
            first_seen_at=now,
            last_seen_at=now,
        )
        db.add(source)
        db.flush()

    return job, created


def import_manual_job(
    db: Session,
    *,
    user_id: str,
    payload: ManualJobImportRequest,
    client: httpx.Client | None = None,
) -> tuple[JobListing, bool]:
    """Import a job manually or from a permitted public listing URL."""
    description = payload.description.strip()
    if not description and payload.fetch_url_if_empty and payload.original_url:
        own_client = client is None
        http = client or httpx.Client(timeout=10.0, follow_redirects=True)
        try:
            if is_url_permitted_by_robots(payload.original_url, http):
                resp = http.get(payload.original_url)
                if resp.status_code < 400:
                    soup = BeautifulSoup(resp.text, "html.parser")
                    description = strip_html_to_text(str(soup))[:20000]
        except httpx.HTTPError:
            pass
        finally:
            if own_client:
                http.close()

    req_quals, pref_quals = extract_qualifications(description)
    ext_id = hash_url(payload.original_url) or compute_dedup_fingerprint(
        payload.company_name,
        payload.title,
        payload.location,
    )

    record = NormalizedJobRecord(
        title=payload.title,
        company_name=payload.company_name,
        description=description,
        source_platform="manual_url" if payload.original_url else "manual_entry",
        external_job_id=ext_id,
        original_url=payload.original_url,
        application_url=payload.application_url or payload.original_url,
        application_method=payload.application_method,
        location=payload.location,
        work_mode=payload.work_mode or infer_work_mode(payload.location, description),
        employment_type=payload.employment_type or infer_employment_type(payload.title, description),
        required_qualifications=req_quals,
        preferred_qualifications=pref_quals,
        salary_text=payload.salary_text,
        deadline_at=payload.deadline_at,
        company_website=payload.company_website,
    )

    job, created = upsert_discovered_job(db, user_id=user_id, record=record)
    record_audit_event(
        db,
        user_id=user_id,
        action="job.manual_import",
        resource_type="job_listing",
        resource_id=job.id,
        details={"created": created, "title": job.title},
    )
    db.commit()
    db.refresh(job)
    return job, created


def run_connector_discovery(
    db: Session,
    *,
    user_id: str,
    payload: ConnectorDiscoveryRequest,
    client: httpx.Client | None = None,
) -> tuple[int, int, int, list[JobListing]]:
    """Run a permitted job-board connector and store deduplicated listings."""
    if payload.connector == "greenhouse":
        if not payload.target:
            raise ValueError("Greenhouse discovery requires a board token in 'target'.")
        records = fetch_greenhouse_jobs(
            payload.target,
            company_name=payload.company_name,
            limit=payload.limit,
            client=client,
        )
    elif payload.connector == "lever":
        if not payload.target:
            raise ValueError("Lever discovery requires a company slug in 'target'.")
        records = fetch_lever_jobs(
            payload.target,
            company_name=payload.company_name,
            limit=payload.limit,
            client=client,
        )
    elif payload.connector == "remotive":
        records = fetch_remotive_jobs(
            search=payload.target,
            limit=payload.limit,
            client=client,
        )
    else:
        raise ValueError(f"Unsupported connector: {payload.connector}")

    created_count = 0
    dedup_count = 0
    jobs: list[JobListing] = []

    for rec in records:
        job, created = upsert_discovered_job(db, user_id=user_id, record=rec)
        if created:
            created_count += 1
        else:
            dedup_count += 1
        jobs.append(job)

    record_audit_event(
        db,
        user_id=user_id,
        action="job.discover",
        resource_type="connector",
        resource_id=payload.connector,
        details={
            "target": payload.target,
            "fetched": len(records),
            "created": created_count,
            "deduplicated": dedup_count,
        },
    )
    db.commit()
    for job in jobs:
        db.refresh(job)

    return len(records), created_count, dedup_count, jobs


def list_jobs(
    db: Session,
    *,
    user_id: str,
    query: str | None = None,
    work_mode: str | None = None,
    employment_type: str | None = None,
    freshness_status: str | None = None,
) -> list[JobListing]:
    stmt = (
        select(JobListing)
        .where(JobListing.user_id == user_id)
        .order_by(JobListing.discovered_at.desc())
    )
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            JobListing.title.ilike(pattern)
            | JobListing.company_name.ilike(pattern)
            | JobListing.location.ilike(pattern)
        )
    if work_mode:
        stmt = stmt.where(JobListing.work_mode == work_mode)
    if employment_type:
        stmt = stmt.where(JobListing.employment_type == employment_type)
    if freshness_status:
        stmt = stmt.where(JobListing.freshness_status == freshness_status)
    return list(db.scalars(stmt).all())


def get_job_detail_for_user(
    db: Session,
    *,
    user_id: str,
    job_id: str,
) -> tuple[JobListing, list[JobSource]]:
    job = db.scalar(
        select(JobListing).where(JobListing.id == job_id, JobListing.user_id == user_id)
    )
    if job is None:
        raise JobNotFoundError("Job listing not found")

    sources = list(
        db.scalars(
            select(JobSource)
            .where(JobSource.job_listing_id == job.id, JobSource.user_id == user_id)
            .order_by(JobSource.first_seen_at.asc())
        ).all()
    )
    return job, sources


def refresh_job_freshness(
    db: Session,
    *,
    user_id: str,
    job_id: str,
    check_remote_url: bool = True,
    client: httpx.Client | None = None,
) -> JobListing:
    """Re-evaluate job freshness via deadline and optional permitted HTTP check."""
    job, _ = get_job_detail_for_user(db, user_id=user_id, job_id=job_id)
    now = utc_now()
    job.last_checked_at = now

    deadline = job.deadline_at
    if deadline is not None:
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        if deadline < now:
            job.freshness_status = "expired"
            job.processing_status = "closed"
            db.commit()
            db.refresh(job)
            return job

    if check_remote_url and job.original_url:
        own_client = client is None
        http = client or httpx.Client(timeout=8.0, follow_redirects=True)
        try:
            if is_url_permitted_by_robots(job.original_url, http):
                resp = http.head(job.original_url)
                if resp.status_code == 405:
                    resp = http.get(job.original_url)
                if resp.status_code in {404, 410}:
                    job.freshness_status = "closed"
                    job.processing_status = "closed"
                elif resp.status_code >= 500:
                    job.freshness_status = "unavailable"
                elif resp.status_code < 400:
                    job.freshness_status = "active"
        except httpx.HTTPError:
            job.freshness_status = "unavailable"
        finally:
            if own_client:
                http.close()

    db.commit()
    db.refresh(job)
    return job
