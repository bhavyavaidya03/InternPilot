import re
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.base import (
    extract_domain,
    is_url_permitted_by_robots,
    normalize_company_name,
)
from app.models.company import Company, RecruiterContact
from app.schemas.directory import (
    CompanyCreateRequest,
    RecruiterContactCreateRequest,
)
from app.services.audit_service import record_audit_event

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
HR_LOCAL_PART_HINTS = ("hr", "career", "careers", "recruit", "talent", "jobs", "hiring", "people")
IGNORED_EMAIL_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "support@", "privacy@", "security@")


class DirectoryNotFoundError(ValueError):
    """Raised when a company or contact is not found for the current user."""


class DuplicateContactError(ValueError):
    """Raised when adding a contact with a duplicate email for the same company."""


def get_or_create_company(
    db: Session,
    *,
    user_id: str,
    name: str,
    website_url: str | None = None,
    careers_url: str | None = None,
    industry: str | None = None,
    description: str | None = None,
) -> tuple[Company, bool]:
    """Find an existing company by normalized name or create a new one."""
    norm = normalize_company_name(name)
    existing = db.scalar(
        select(Company).where(Company.user_id == user_id, Company.normalized_name == norm)
    )
    if existing is not None:
        updated = False
        if website_url and not existing.website_url:
            existing.website_url = website_url
            existing.domain = existing.domain or extract_domain(website_url)
            updated = True
        if careers_url and not existing.careers_url:
            existing.careers_url = careers_url
            updated = True
        if industry and not existing.industry:
            existing.industry = industry
            updated = True
        if updated:
            db.flush()
        return existing, False

    domain = extract_domain(website_url or careers_url)
    company = Company(
        user_id=user_id,
        name=name.strip(),
        normalized_name=norm,
        website_url=website_url,
        careers_url=careers_url,
        domain=domain,
        industry=industry,
        description=description,
    )
    db.add(company)
    db.flush()
    return company, True


def create_company(db: Session, user_id: str, payload: CompanyCreateRequest) -> Company:
    """Create or update a company record in the user's directory."""
    company, created = get_or_create_company(
        db,
        user_id=user_id,
        name=payload.name,
        website_url=payload.website_url,
        careers_url=payload.careers_url,
        industry=payload.industry,
        description=payload.description,
    )
    record_audit_event(
        db,
        user_id=user_id,
        action="company.upsert",
        resource_type="company",
        resource_id=company.id,
        details={"created": created, "name": company.name},
    )
    db.commit()
    db.refresh(company)
    return company


def list_companies(db: Session, user_id: str, query: str | None = None) -> list[Company]:
    stmt = select(Company).where(Company.user_id == user_id).order_by(Company.name.asc())
    if query:
        stmt = stmt.where(Company.name.ilike(f"%{query.strip()}%"))
    return list(db.scalars(stmt).all())


def get_company_for_user(db: Session, user_id: str, company_id: str) -> Company:
    company = db.scalar(
        select(Company).where(Company.id == company_id, Company.user_id == user_id)
    )
    if company is None:
        raise DirectoryNotFoundError("Company not found")
    return company


def create_contact(
    db: Session,
    user_id: str,
    payload: RecruiterContactCreateRequest,
) -> RecruiterContact:
    """Create a recruiter contact with duplicate detection and explicit verification status."""
    get_company_for_user(db, user_id, payload.company_id)
    normalized_email = payload.email.strip().lower() if payload.email else None

    if normalized_email:
        dup = db.scalar(
            select(RecruiterContact).where(
                RecruiterContact.user_id == user_id,
                RecruiterContact.company_id == payload.company_id,
                RecruiterContact.normalized_email == normalized_email,
            )
        )
        if dup is not None:
            raise DuplicateContactError(
                f"Contact with email {normalized_email} already exists for this company."
            )

    if payload.verification_status == "verified_official" and not payload.source_url:
        raise ValueError("Verified official contacts require a recorded source_url.")

    contact = RecruiterContact(
        user_id=user_id,
        company_id=payload.company_id,
        job_listing_id=payload.job_listing_id,
        full_name=payload.full_name.strip() if payload.full_name else None,
        role_title=payload.role_title.strip() if payload.role_title else None,
        email=payload.email.strip() if payload.email else None,
        normalized_email=normalized_email,
        phone=payload.phone.strip() if payload.phone else None,
        contact_type=payload.contact_type,
        source_url=payload.source_url,
        verification_status=payload.verification_status,
        confidence_notes=payload.confidence_notes,
    )
    db.add(contact)
    db.flush()

    record_audit_event(
        db,
        user_id=user_id,
        action="contact.create",
        resource_type="recruiter_contact",
        resource_id=contact.id,
        details={
            "company_id": contact.company_id,
            "verification_status": contact.verification_status,
        },
    )
    db.commit()
    db.refresh(contact)
    return contact


def list_contacts(
    db: Session,
    *,
    user_id: str,
    company_id: str | None = None,
    job_listing_id: str | None = None,
    query: str | None = None,
) -> list[RecruiterContact]:
    """List and filter contacts strictly scoped to user_id."""
    stmt = (
        select(RecruiterContact)
        .where(RecruiterContact.user_id == user_id)
        .order_by(RecruiterContact.verification_status.asc(), RecruiterContact.created_at.desc())
    )
    if company_id:
        stmt = stmt.where(RecruiterContact.company_id == company_id)
    if job_listing_id:
        stmt = stmt.where(RecruiterContact.job_listing_id == job_listing_id)
    if query:
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            RecruiterContact.full_name.ilike(pattern)
            | RecruiterContact.role_title.ilike(pattern)
            | RecruiterContact.email.ilike(pattern)
        )
    return list(db.scalars(stmt).all())


def _classify_contact_type(email: str) -> str:
    local = email.split("@", 1)[0].lower()
    if "talent" in local:
        return "talent_acquisition"
    if "recruit" in local:
        return "recruiter"
    if "hr" in local or "people" in local:
        return "hr"
    return "general_careers"


def discover_contacts_from_website(
    db: Session,
    *,
    user_id: str,
    company_id: str,
    target_url: str | None = None,
    client: httpx.Client | None = None,
) -> tuple[list[str], list[RecruiterContact], str]:
    """Discover ONLY explicitly published HR/career emails on official company pages.

    Never fabricates email addresses or marks inferred patterns as verified.
    """
    company = get_company_for_user(db, user_id, company_id)
    candidate_urls: list[str] = []
    for raw_url in (target_url, company.careers_url, company.website_url):
        if raw_url and raw_url.strip() and raw_url.strip() not in candidate_urls:
            candidate_urls.append(raw_url.strip())

    if not candidate_urls:
        return (
            [],
            [],
            "No company website or careers URL is configured. Add an official URL before running discovery.",
        )

    own_client = client is None
    http = client or httpx.Client(
        timeout=10.0,
        follow_redirects=True,
        headers={"User-Agent": "InternPilotBot/0.1"},
    )
    checked_urls: list[str] = []
    discovered_contacts: list[RecruiterContact] = []

    try:
        # Check initial pages + any obvious /careers or /contact links found on the homepage
        queue = list(candidate_urls)
        seen_urls: set[str] = set()
        max_pages = 3

        while queue and len(checked_urls) < max_pages:
            url = queue.pop(0)
            if url in seen_urls:
                continue
            seen_urls.add(url)

            if not is_url_permitted_by_robots(url, http):
                continue

            try:
                resp = http.get(url)
            except httpx.HTTPError:
                continue

            checked_urls.append(url)
            if resp.status_code >= 400 or "text/html" not in resp.headers.get("content-type", "text/html"):
                continue

            soup = BeautifulSoup(resp.text, "html.parser")
            found_emails: set[str] = set()

            for anchor in soup.find_all("a", href=True):
                href = anchor["href"].strip()
                if href.lower().startswith("mailto:"):
                    email_val = href[7:].split("?")[0].strip()
                    if EMAIL_RE.fullmatch(email_val):
                        found_emails.add(email_val)
                elif len(queue) < 4 and any(
                    kw in href.lower() for kw in ("career", "jobs", "contact", "hiring")
                ):
                    joined = urljoin(url, href)
                    if extract_domain(joined) == extract_domain(url):
                        queue.append(joined)

            for match in EMAIL_RE.findall(soup.get_text(" ")):
                found_emails.add(match)

            official_domain = company.domain or extract_domain(url)
            for email in sorted(found_emails):
                normalized = email.lower()
                if normalized.startswith(IGNORED_EMAIL_PREFIXES):
                    continue
                email_domain = normalized.split("@", 1)[1]
                local_part = normalized.split("@", 1)[0]
                is_hr_related = any(hint in local_part for hint in HR_LOCAL_PART_HINTS)
                is_official_domain = bool(
                    official_domain and (email_domain == official_domain or email_domain.endswith(f".{official_domain}"))
                )
                if not is_hr_related and not is_official_domain:
                    continue

                existing = db.scalar(
                    select(RecruiterContact).where(
                        RecruiterContact.user_id == user_id,
                        RecruiterContact.company_id == company.id,
                        RecruiterContact.normalized_email == normalized,
                    )
                )
                if existing is not None:
                    continue

                verification_status = (
                    "verified_official" if is_official_domain else "public_unverified"
                )
                contact = RecruiterContact(
                    user_id=user_id,
                    company_id=company.id,
                    email=email,
                    normalized_email=normalized,
                    contact_type=_classify_contact_type(normalized),
                    source_url=url,
                    verification_status=verification_status,
                    confidence_notes=(
                        f"Published on official company domain ({official_domain})."
                        if is_official_domain
                        else f"Found on {url} with external email domain ({email_domain}); verify manually."
                    ),
                )
                db.add(contact)
                db.flush()
                discovered_contacts.append(contact)
    finally:
        if own_client:
            http.close()

    record_audit_event(
        db,
        user_id=user_id,
        action="contact.discover",
        resource_type="company",
        resource_id=company.id,
        details={
            "urls_checked": checked_urls,
            "contacts_found": len(discovered_contacts),
        },
    )
    db.commit()
    for c in discovered_contacts:
        db.refresh(c)

    if not checked_urls:
        msg = "Could not fetch the target URLs (blocked by robots.txt, unreachable, or invalid URL)."
    elif not discovered_contacts:
        msg = "No public HR or careers email address was published on the checked pages."
    else:
        msg = f"Discovered {len(discovered_contacts)} published contact(s) from official pages."

    return checked_urls, discovered_contacts, msg
