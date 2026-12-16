import ipaddress
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.connectors.base import extract_domain
from app.models.company import Company, RecruiterContact
from app.models.evaluation import VerificationEvidence
from app.models.job import JobListing

TRUSTED_ATS_DOMAINS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workday.com",
    "myworkdayjobs.com",
    "remotive.com",
    "smartrecruiters.com",
)
URL_SHORTENERS = ("bit.ly", "tinyurl.com", "t.co", "goo.gl", "rb.gy", "ow.ly", "is.gd")

SCAM_FEE_PATTERNS = (
    r"\bregistration\s+fee\b",
    r"\btraining\s+fee\b",
    r"\bsecurity\s+deposit\b",
    r"\bpay\s+to\s+apply\b",
    r"\brefundable\s+deposit\b",
    r"\bprocessing\s+fee\b",
    r"\bwire\s+transfer\b",
    r"\bupfront\s+payment\b",
    r"\bcrypto\s+wallet\b",
)

SENSITIVE_INFO_PATTERNS = (
    r"\bbank\s+account\s+(number|details)\b",
    r"\bcredit\s+card\b",
    r"\bdebit\s+card\b",
    r"\bssn\b",
    r"\baadhaar\b",
    r"\bpan\s+card\b",
    r"\bwhatsapp\s+only\b",
    r"\btelegram\s+(only|interview)\b",
)

MISLEADING_PATTERNS = (
    r"\bguaranteed\s+(job|placement|income)\b",
    r"\bno\s+experience\s+needed.*earn\s+\$?\d{4,}\b",
    r"\bget\s+rich\s+quick\b",
)

VERIFICATION_DISCLAIMER = (
    "Automated verification evaluates observable signals only and does not guarantee employer legitimacy."
)


@dataclass(slots=True)
class CheckResult:
    check_name: str
    outcome: str  # pass | warn | fail
    severity: str  # info | medium | high
    summary: str
    details: dict[str, Any]


def _host_matches(host: str | None, domains: tuple[str, ...]) -> bool:
    if not host:
        return False
    return any(host == d or host.endswith(f".{d}") for d in domains)


def _is_ip_host(host: str | None) -> bool:
    if not host:
        return False
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def evaluate_job_credibility(
    db: Session,
    *,
    user_id: str,
    job: JobListing,
) -> tuple[str, dict[str, Any], list[VerificationEvidence]]:
    """Run deterministic credibility checks and store VerificationEvidence rows."""
    company = db.scalar(
        select(Company).where(Company.id == job.company_id, Company.user_id == user_id)
    )
    verified_contacts_count = len(
        db.scalars(
            select(RecruiterContact).where(
                RecruiterContact.company_id == job.company_id,
                RecruiterContact.user_id == user_id,
                RecruiterContact.verification_status == "verified_official",
            )
        ).all()
    )

    checks: list[CheckResult] = []
    orig_domain = extract_domain(job.original_url)
    app_domain = extract_domain(job.application_url)
    company_domain = company.domain if company else None

    # 1. Source credibility check
    if job.source_platform in {"greenhouse", "lever", "remotive"} or _host_matches(
        orig_domain, TRUSTED_ATS_DOMAINS
    ):
        checks.append(
            CheckResult(
                check_name="source_credibility",
                outcome="pass",
                severity="info",
                summary=f"Listed via recognized job platform/ATS ({job.source_platform}).",
                details={"source_platform": job.source_platform, "domain": orig_domain},
            )
        )
    elif company_domain and orig_domain and (
        orig_domain == company_domain or orig_domain.endswith(f".{company_domain}")
    ):
        checks.append(
            CheckResult(
                check_name="source_credibility",
                outcome="pass",
                severity="info",
                summary=f"Listing URL matches recorded official company domain ({company_domain}).",
                details={"company_domain": company_domain, "listing_domain": orig_domain},
            )
        )
    else:
        checks.append(
            CheckResult(
                check_name="source_credibility",
                outcome="warn",
                severity="medium",
                summary="Listing lacks verified official company website or recognized ATS provenance.",
                details={
                    "source_platform": job.source_platform,
                    "listing_domain": orig_domain,
                    "company_domain": company_domain,
                },
            )
        )

    # 2. Application URL plausibility & safety
    target_url = job.application_url or job.original_url
    if target_url:
        parsed = urlparse(target_url)
        target_host = extract_domain(target_url)
        if _host_matches(target_host, URL_SHORTENERS) or _is_ip_host(target_host):
            checks.append(
                CheckResult(
                    check_name="application_url_safety",
                    outcome="fail",
                    severity="high",
                    summary=f"Application destination uses a URL shortener or raw IP ({target_host}).",
                    details={"application_url": target_url},
                )
            )
        elif parsed.scheme != "https":
            checks.append(
                CheckResult(
                    check_name="application_url_safety",
                    outcome="warn",
                    severity="medium",
                    summary="Application URL is not using HTTPS.",
                    details={"application_url": target_url},
                )
            )
        elif orig_domain and app_domain and orig_domain != app_domain and not _host_matches(
            app_domain, TRUSTED_ATS_DOMAINS
        ):
            checks.append(
                CheckResult(
                    check_name="application_url_safety",
                    outcome="warn",
                    severity="medium",
                    summary=f"Application domain ({app_domain}) differs from listing domain ({orig_domain}).",
                    details={"original_domain": orig_domain, "application_domain": app_domain},
                )
            )
        else:
            checks.append(
                CheckResult(
                    check_name="application_url_safety",
                    outcome="pass",
                    severity="info",
                    summary="Application URL uses HTTPS and a plausible destination.",
                    details={"application_url": target_url},
                )
            )
    elif job.application_method == "email" and verified_contacts_count > 0:
        checks.append(
            CheckResult(
                check_name="application_url_safety",
                outcome="pass",
                severity="info",
                summary="Email application backed by verified official company contact.",
                details={"verified_contacts_count": verified_contacts_count},
            )
        )
    else:
        checks.append(
            CheckResult(
                check_name="application_url_safety",
                outcome="warn",
                severity="medium",
                summary="No application URL or verified official HR contact is attached.",
                details={"application_method": job.application_method},
            )
        )

    # 3. Fee / sensitive information / scam signals
    text_blob = f"{job.title}\n{job.description}".lower()
    fee_hits = [pat for pat in SCAM_FEE_PATTERNS if re.search(pat, text_blob)]
    sensitive_hits = [pat for pat in SENSITIVE_INFO_PATTERNS if re.search(pat, text_blob)]
    if fee_hits or sensitive_hits:
        checks.append(
            CheckResult(
                check_name="scam_and_fee_signals",
                outcome="fail",
                severity="high",
                summary="Listing requests upfront fees, sensitive financial/ID details, or unverified messaging-only screening.",
                details={"fee_patterns": fee_hits, "sensitive_patterns": sensitive_hits},
            )
        )
    else:
        checks.append(
            CheckResult(
                check_name="scam_and_fee_signals",
                outcome="pass",
                severity="info",
                summary="No upfront fee or sensitive financial-info requests detected.",
                details={},
            )
        )

    # 4. Misleading claims check
    misleading_hits = [pat for pat in MISLEADING_PATTERNS if re.search(pat, text_blob)]
    if misleading_hits:
        checks.append(
            CheckResult(
                check_name="misleading_claims",
                outcome="fail",
                severity="high",
                summary="Job description contains misleading or unrealistic guarantee claims.",
                details={"patterns": misleading_hits},
            )
        )

    # 5. Freshness check
    if job.freshness_status in {"expired", "closed", "unavailable"}:
        checks.append(
            CheckResult(
                check_name="listing_freshness",
                outcome="warn",
                severity="medium",
                summary=f"Listing freshness is '{job.freshness_status}'.",
                details={"freshness_status": job.freshness_status},
            )
        )

    # Classify overall verification status
    has_high_fail = any(c.outcome == "fail" and c.severity == "high" for c in checks)
    has_warnings = any(c.outcome in {"warn", "fail"} for c in checks)

    if has_high_fail:
        status = "high_risk"
    elif has_warnings:
        status = "needs_review"
    else:
        status = "verified_high_confidence"

    # Replace previous evidence rows for this listing cleanly
    db.execute(
        delete(VerificationEvidence).where(
            VerificationEvidence.user_id == user_id,
            VerificationEvidence.job_listing_id == job.id,
        )
    )
    evidence_rows: list[VerificationEvidence] = []
    for chk in checks:
        row = VerificationEvidence(
            user_id=user_id,
            job_listing_id=job.id,
            check_name=chk.check_name,
            outcome=chk.outcome,
            severity=chk.severity,
            summary=chk.summary,
            details=chk.details,
        )
        db.add(row)
        evidence_rows.append(row)

    findings = {
        "classification": status,
        "disclaimer": VERIFICATION_DISCLAIMER,
        "verified_official_contacts": verified_contacts_count,
        "high_risk_flags": [c.summary for c in checks if c.outcome == "fail"],
        "warnings": [c.summary for c in checks if c.outcome == "warn"],
    }
    job.verification_status = status
    job.verification_findings = findings
    db.flush()

    return status, findings, evidence_rows
