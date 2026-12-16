import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now


class VerificationEvidence(Base):
    """Individual credibility/authenticity check recorded for a job listing."""

    __tablename__ = "verification_evidence"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_listing_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("job_listings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    check_name: Mapped[str] = mapped_column(String(80), nullable=False)
    outcome: Mapped[str] = mapped_column(String(32), nullable=False)  # pass | warn | fail
    severity: Mapped[str] = mapped_column(String(20), nullable=False)  # info | medium | high
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )


class JobMatch(Base, TimestampMixin):
    """Explainable suitability, eligibility, and matching evaluation for a job and user."""

    __tablename__ = "job_matches"
    __table_args__ = (
        UniqueConstraint("user_id", "job_listing_id", name="uq_job_matches_user_job"),
    )

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_listing_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("job_listings.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    resume_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("resumes.id", ondelete="SET NULL"),
        nullable=True,
    )

    match_score: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    eligibility_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    eligibility_issues: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    matched_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    missing_skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    mandatory_requirements: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    desirable_requirements: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    recommendation: Mapped[str] = mapped_column(
        String(32),
        default="requires_review",
        nullable=False,
    )  # suitable | unsuitable | requires_review
    review_reasons: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    methodology_explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    improvement_suggestions: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    user_decision: Mapped[str | None] = mapped_column(
        String(32),
        nullable=True,
    )  # approved | rejected | None
    user_decision_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
