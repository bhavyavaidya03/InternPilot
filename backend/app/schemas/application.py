from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ApplicationStatus = Literal[
    "discovered",
    "awaiting_verification",
    "pending_user_review",
    "eligible_to_apply",
    "application_prepared",
    "awaiting_approval",
    "submitted",
    "submission_failed",
    "under_review",
    "assessment_or_interview",
    "offer_received",
    "rejected",
    "withdrawn",
    "closed_or_expired",
]

StatusConfidence = Literal["confirmed", "user_reported", "system"]
ApplicationMethod = Literal["api_integration", "company_portal", "email", "manual"]


class ApplicationPrepareRequest(BaseModel):
    job_listing_id: str
    resume_id: str | None = None
    recruiter_contact_id: str | None = None
    application_method: ApplicationMethod | None = None
    notes: str | None = Field(default=None, max_length=2000)
    custom_answers: dict[str, str] = Field(default_factory=dict)


class ApplicationSubmitRequest(BaseModel):
    idempotency_key: str = Field(min_length=4, max_length=128)
    outcome: Literal["submitted", "failed"] = "submitted"
    confirmation_id: str | None = Field(default=None, max_length=255)
    manual_confirmed: bool = False
    error_message: str | None = Field(default=None, max_length=2000)
    evidence: dict[str, Any] = Field(default_factory=dict)


class ApplicationStatusUpdateRequest(BaseModel):
    status: ApplicationStatus
    confidence: StatusConfidence = "user_reported"
    reason: str | None = Field(default=None, max_length=1000)


class ApplicationAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    idempotency_key: str
    attempt_number: int
    method: str
    outcome: str
    confirmation_id: str | None
    error_message: str | None
    evidence: dict[str, Any]
    attempted_at: datetime


class ApplicationStatusHistoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    from_status: str | None
    to_status: str
    confidence: str
    reason: str | None
    changed_by: str
    changed_at: datetime


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    job_listing_id: str
    resume_id: str | None
    recruiter_contact_id: str | None
    company_name: str
    job_title: str
    source_platform: str
    original_url: str | None
    application_url: str | None
    application_method: str
    match_score_snapshot: int | None
    notes: str | None
    status: str
    status_confidence: str
    applied_at: datetime | None
    last_activity_at: datetime
    next_action: str | None
    follow_up_eligible: bool
    follow_up_due_at: datetime | None
    submission_confirmation_id: str | None
    submission_evidence: dict[str, Any]
    prepared_payload: dict[str, Any]
    elapsed_days: int | None = None
    created_at: datetime
    updated_at: datetime


class ApplicationDetailResponse(ApplicationResponse):
    attempts: list[ApplicationAttemptResponse] = Field(default_factory=list)
    history: list[ApplicationStatusHistoryResponse] = Field(default_factory=list)


class DashboardStatsResponse(BaseModel):
    total_jobs_discovered: int
    pending_reviews: int
    eligible_jobs: int
    total_applications: int
    awaiting_approval: int
    submitted: int
    failed_submissions: int
    interviews: int
    offers: int
    rejections: int
    upcoming_follow_ups: int
