import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now


class JobListing(Base, TimestampMixin):
    """Canonical deduplicated job or internship opportunity."""

    __tablename__ = "job_listings"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_fingerprint", name="uq_jobs_user_fingerprint"),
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
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    company_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_platform: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    original_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    application_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    application_method: Mapped[str] = mapped_column(
        String(40),
        default="company_portal",
        nullable=False,
    )
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    work_mode: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)
    employment_type: Mapped[str] = mapped_column(String(32), default="unknown", nullable=False)

    required_qualifications: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_qualifications: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    salary_text: Mapped[str | None] = mapped_column(String(150), nullable=True)
    salary_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)

    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    dedup_fingerprint: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    canonical_url_hash: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)

    freshness_status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)
    verification_status: Mapped[str] = mapped_column(String(40), default="pending", nullable=False)
    verification_findings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    processing_status: Mapped[str] = mapped_column(String(40), default="discovered", nullable=False)


class JobSource(Base, TimestampMixin):
    """Tracks every platform/URL where a canonical JobListing was observed."""

    __tablename__ = "job_sources"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "source_platform",
            "external_job_id",
            name="uq_job_sources_user_platform_ext_id",
        ),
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
    source_platform: Mapped[str] = mapped_column(String(64), nullable=False)
    external_job_id: Mapped[str] = mapped_column(String(255), nullable=False)
    listing_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
