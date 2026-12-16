import uuid
from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class CareerProfile(Base, TimestampMixin):
    """User career profile: education, skills, projects, experience, and eligibility."""

    __tablename__ = "career_profiles"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    headline: Mapped[str | None] = mapped_column(String(200), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    location: Mapped[str | None] = mapped_column(String(150), nullable=True)
    experience_level: Mapped[str] = mapped_column(String(32), default="fresher", nullable=False)
    graduation_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    highest_degree: Mapped[str | None] = mapped_column(String(150), nullable=True)
    institution: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gpa: Mapped[str | None] = mapped_column(String(32), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    github_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    portfolio_url: Mapped[str | None] = mapped_column(String(500), nullable=True)

    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    education: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    experience: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    projects: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    certifications: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    work_authorization: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class CareerPreference(Base, TimestampMixin):
    """User job discovery preferences, exclusions, and automation safety settings."""

    __tablename__ = "career_preferences"

    id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
        default=lambda: str(uuid.uuid4()),
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    preferred_roles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_industries: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_categories: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    preferred_locations: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    work_modes: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    employment_types: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    min_compensation_amount: Mapped[int | None] = mapped_column(Integer, nullable=True)
    compensation_currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    compensation_period: Mapped[str] = mapped_column(String(20), default="annual", nullable=False)

    excluded_companies: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    excluded_industries: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    excluded_roles: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    excluded_keywords: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    automation_mode: Mapped[str] = mapped_column(String(32), default="review", nullable=False)
    require_approval_before_send: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    autonomous_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    automation_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    min_match_score_for_auto: Mapped[int] = mapped_column(Integer, default=75, nullable=False)
