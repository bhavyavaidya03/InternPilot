from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class JobSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source_platform: str
    external_job_id: str
    listing_url: str | None
    first_seen_at: datetime
    last_seen_at: datetime


class JobListingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    company_id: str
    title: str
    company_name: str
    description: str
    source_platform: str
    original_url: str | None
    application_url: str | None
    application_method: str
    location: str | None
    work_mode: str
    employment_type: str
    required_qualifications: list[str]
    preferred_qualifications: list[str]
    salary_text: str | None
    salary_min: int | None
    salary_max: int | None
    salary_currency: str | None
    posted_at: datetime | None
    discovered_at: datetime
    deadline_at: datetime | None
    last_checked_at: datetime | None
    freshness_status: str
    verification_status: str
    verification_findings: dict[str, Any]
    processing_status: str


class JobListingDetailResponse(JobListingResponse):
    sources: list[JobSourceResponse] = Field(default_factory=list)


class ManualJobImportRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    company_name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=30000)
    original_url: str | None = Field(default=None, max_length=1000)
    application_url: str | None = Field(default=None, max_length=1000)
    application_method: Literal["api_integration", "company_portal", "email", "manual"] = (
        "company_portal"
    )
    location: str | None = Field(default=None, max_length=200)
    work_mode: Literal["remote", "hybrid", "onsite", "unknown"] | None = None
    employment_type: Literal[
        "internship",
        "full_time",
        "part_time",
        "entry_level",
        "contract",
        "unknown",
    ] | None = None
    salary_text: str | None = Field(default=None, max_length=150)
    deadline_at: datetime | None = None
    company_website: str | None = Field(default=None, max_length=500)
    fetch_url_if_empty: bool = False


class ConnectorDiscoveryRequest(BaseModel):
    connector: Literal["greenhouse", "lever", "remotive"]
    target: str | None = Field(
        default=None,
        max_length=200,
        description="Board token (greenhouse), company slug (lever), or search query (remotive).",
    )
    company_name: str | None = Field(default=None, max_length=200)
    limit: int = Field(default=15, ge=1, le=50)


class ConnectorDiscoveryResponse(BaseModel):
    connector: str
    fetched_count: int
    created_count: int
    deduplicated_count: int
    jobs: list[JobListingResponse]
