import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, utc_now


class Company(Base, TimestampMixin):
    """Normalized company record scoped per user."""

    __tablename__ = "companies"
    __table_args__ = (
        UniqueConstraint("user_id", "normalized_name", name="uq_companies_user_norm_name"),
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
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    careers_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    domain: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    industry: Mapped[str | None] = mapped_column(String(150), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    verification_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class RecruiterContact(Base, TimestampMixin):
    """HR, recruiter, or hiring contact linked to a company and optionally a job."""

    __tablename__ = "recruiter_contacts"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "company_id",
            "normalized_email",
            name="uq_contacts_user_company_email",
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
    company_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("companies.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    job_listing_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("job_listings.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    full_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    role_title: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    normalized_email: Mapped[str | None] = mapped_column(String(320), index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    contact_type: Mapped[str] = mapped_column(String(50), default="recruiter", nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    discovery_date: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        nullable=False,
    )
    verification_status: Mapped[str] = mapped_column(
        String(40),
        default="public_unverified",
        nullable=False,
    )
    confidence_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
