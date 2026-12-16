from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.jobs import JobListingResponse


class VerificationEvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    check_name: str
    outcome: str
    severity: str
    summary: str
    details: dict[str, Any]
    checked_at: datetime


class JobMatchResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_listing_id: str
    resume_id: str | None
    match_score: int
    eligibility_passed: bool
    eligibility_issues: list[str]
    matched_skills: list[str]
    missing_skills: list[str]
    mandatory_requirements: list[str]
    desirable_requirements: list[str]
    recommendation: str
    review_reasons: list[str]
    methodology_explanation: str
    improvement_suggestions: list[str]
    user_decision: str | None
    user_decision_notes: str | None
    decided_at: datetime | None
    updated_at: datetime


class JobEvaluationResponse(BaseModel):
    job: JobListingResponse
    match: JobMatchResponse
    verification_evidence: list[VerificationEvidenceResponse]


class ReviewQueueItemResponse(BaseModel):
    job: JobListingResponse
    match: JobMatchResponse | None
    verification_evidence: list[VerificationEvidenceResponse]


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    notes: str | None = Field(default=None, max_length=1000)


class BatchEvaluateResponse(BaseModel):
    evaluated_count: int
    eligible_count: int
    pending_review_count: int
    ineligible_count: int
