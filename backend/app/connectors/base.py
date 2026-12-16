import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

TRACKING_QUERY_PREFIXES = ("utm_", "gh_src", "lever-", "ref", "fbclid", "gclid")
COMPANY_SUFFIX_RE = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|corp|corporation|pvt|private|plc|gmbh|co)\b\.?",
    re.IGNORECASE,
)


@dataclass(slots=True)
class NormalizedJobRecord:
    """Standardized job representation produced by all discovery connectors."""

    title: str
    company_name: str
    description: str
    source_platform: str
    external_job_id: str
    original_url: str | None = None
    application_url: str | None = None
    application_method: str = "company_portal"
    location: str | None = None
    work_mode: str = "unknown"
    employment_type: str = "unknown"
    required_qualifications: list[str] = field(default_factory=list)
    preferred_qualifications: list[str] = field(default_factory=list)
    salary_text: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    posted_at: datetime | None = None
    deadline_at: datetime | None = None
    company_website: str | None = None
    raw_payload: dict[str, Any] = field(default_factory=dict)


def normalize_company_name(name: str) -> str:
    """Normalize company name for deduplication across sources."""
    cleaned = COMPANY_SUFFIX_RE.sub("", name.lower())
    cleaned = re.sub(r"[^a-z0-9]+", " ", cleaned).strip()
    return cleaned or name.strip().lower()


def normalize_job_title(title: str) -> str:
    """Normalize job title for cross-source deduplication."""
    cleaned = re.sub(r"\([^)]*\)", " ", title.lower())
    cleaned = re.sub(r"[^a-z0-9+#]+", " ", cleaned).strip()
    return cleaned


def normalize_location(location: str | None) -> str:
    """Normalize location string for deduplication."""
    if not location:
        return "unspecified"
    cleaned = re.sub(r"[^a-z0-9]+", " ", location.lower()).strip()
    return cleaned or "unspecified"


def compute_dedup_fingerprint(company_name: str, title: str, location: str | None) -> str:
    """Compute a deterministic SHA-256 fingerprint for an opportunity."""
    canonical = "|".join([
        normalize_company_name(company_name),
        normalize_job_title(title),
        normalize_location(location),
    ])
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def canonicalize_url(url: str | None) -> str | None:
    """Strip tracking query parameters and fragments from a URL."""
    if not url:
        return None
    parsed = urlparse(url.strip())
    if not parsed.scheme or not parsed.netloc:
        return url.strip()
    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not any(k.lower().startswith(prefix) for prefix in TRACKING_QUERY_PREFIXES)
    ]
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path.rstrip("/") or "/",
        parsed.params,
        urlencode(filtered_query),
        "",
    ))


def hash_url(url: str | None) -> str | None:
    """Hash a canonicalized URL for exact URL duplicate matching."""
    canonical = canonicalize_url(url)
    if not canonical:
        return None
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def extract_domain(url: str | None) -> str | None:
    """Extract lowercase hostname without leading www. from a URL."""
    if not url:
        return None
    host = urlparse(url.strip()).netloc.lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    return host or None


def strip_html_to_text(html_content: str) -> str:
    """Safely convert HTML job descriptions into clean plain text."""
    if not html_content:
        return ""
    soup = BeautifulSoup(html_content, "html.parser")
    for tag in soup(["script", "style", "noscript", "iframe"]):
        tag.decompose()
    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines)


def infer_work_mode(location: str | None, text: str = "") -> str:
    """Infer remote/hybrid/onsite from listing location and description."""
    combined = f"{location or ''} {text}".lower()
    if "hybrid" in combined:
        return "hybrid"
    if "remote" in combined or "work from home" in combined or "wfh" in combined:
        return "remote"
    if "on-site" in combined or "onsite" in combined or "in-office" in combined:
        return "onsite"
    return "unknown"


def infer_employment_type(title: str, text: str = "") -> str:
    """Infer internship/full_time/part_time/entry_level/contract from title/text."""
    combined_title = title.lower()
    combined = f"{title} {text}".lower()
    if "intern" in combined_title or "internship" in combined:
        return "internship"
    if "part-time" in combined or "part time" in combined:
        return "part_time"
    if "contract" in combined_title or "freelance" in combined_title:
        return "contract"
    if "entry level" in combined or "entry-level" in combined or "new grad" in combined or "fresher" in combined:
        return "entry_level"
    if "full-time" in combined or "full time" in combined:
        return "full_time"
    return "unknown"


def extract_qualifications(description_text: str) -> tuple[list[str], list[str]]:
    """Extract bulleted required vs. preferred qualification lines when clearly labeled."""
    required: list[str] = []
    preferred: list[str] = []
    bucket: str | None = None

    for raw_line in description_text.splitlines():
        line = raw_line.strip(" \t•-*")
        if not line:
            continue
        lower = line.lower()
        if any(
            heading in lower
            for heading in ("required", "requirements", "must have", "minimum qualifications", "what you bring")
        ) and len(line) < 80:
            bucket = "required"
            continue
        if any(
            heading in lower
            for heading in ("preferred", "nice to have", "bonus", "plus")
        ) and len(line) < 80:
            bucket = "preferred"
            continue

        if bucket == "required" and len(required) < 12:
            required.append(line[:300])
        elif bucket == "preferred" and len(preferred) < 10:
            preferred.append(line[:300])

    return required, preferred


def is_url_permitted_by_robots(
    url: str,
    client: httpx.Client,
    user_agent: str = "InternPilotBot",
) -> bool:
    """Check robots.txt before fetching general career websites; fail closed on disallow."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return False

    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        resp = client.get(robots_url, timeout=5.0)
    except httpx.HTTPError:
        return True

    if resp.status_code >= 400:
        return True

    parser = RobotFileParser()
    parser.parse(resp.text.splitlines())
    return parser.can_fetch(user_agent, url)
