from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class EducationItem(BaseModel):
    institution: str = Field(min_length=1, max_length=200)
    degree: str = Field(min_length=1, max_length=150)
    field: str | None = Field(default=None, max_length=150)
    start_year: int | None = Field(default=None, ge=1950, le=2100)
    end_year: int | None = Field(default=None, ge=1950, le=2100)
    grade: str | None = Field(default=None, max_length=50)


class ExperienceItem(BaseModel):
    company: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=150)
    start_date: str | None = Field(default=None, max_length=40)
    end_date: str | None = Field(default=None, max_length=40)
    current: bool = False
    description: str | None = Field(default=None, max_length=3000)


class ProjectItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    url: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=2000)
    technologies: list[str] = Field(default_factory=list)


class CertificationItem(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    issuer: str | None = Field(default=None, max_length=150)
    year: int | None = Field(default=None, ge=1950, le=2100)
    url: str | None = Field(default=None, max_length=500)


class WorkAuthorization(BaseModel):
    country: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=120)
    requires_sponsorship: bool = False
    notes: str | None = Field(default=None, max_length=500)


ExperienceLevel = Literal["student", "fresher", "junior", "mid", "senior", "other"]
WorkMode = Literal["remote", "hybrid", "onsite"]
EmploymentType = Literal["internship", "full_time", "part_time", "entry_level", "contract"]
CompensationPeriod = Literal["hourly", "monthly", "annual"]
AutomationMode = Literal["review", "approval", "autonomous"]


class CareerProfileUpdate(BaseModel):
    headline: str | None = Field(default=None, max_length=200)
    summary: str | None = Field(default=None, max_length=4000)
    phone: str | None = Field(default=None, max_length=40)
    location: str | None = Field(default=None, max_length=150)
    experience_level: ExperienceLevel = "fresher"
    graduation_year: int | None = Field(default=None, ge=1970, le=2040)
    highest_degree: str | None = Field(default=None, max_length=150)
    institution: str | None = Field(default=None, max_length=200)
    gpa: str | None = Field(default=None, max_length=32)
    linkedin_url: str | None = Field(default=None, max_length=500)
    github_url: str | None = Field(default=None, max_length=500)
    portfolio_url: str | None = Field(default=None, max_length=500)
    skills: list[str] = Field(default_factory=list)
    education: list[EducationItem] = Field(default_factory=list)
    experience: list[ExperienceItem] = Field(default_factory=list)
    projects: list[ProjectItem] = Field(default_factory=list)
    certifications: list[CertificationItem] = Field(default_factory=list)
    work_authorization: WorkAuthorization = Field(default_factory=WorkAuthorization)


class CareerProfileResponse(CareerProfileUpdate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    updated_at: datetime


class CareerPreferenceUpdate(BaseModel):
    preferred_roles: list[str] = Field(default_factory=list)
    preferred_industries: list[str] = Field(default_factory=list)
    preferred_categories: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    work_modes: list[WorkMode] = Field(default_factory=list)
    employment_types: list[EmploymentType] = Field(default_factory=list)
    min_compensation_amount: int | None = Field(default=None, ge=0)
    compensation_currency: str = Field(default="USD", min_length=3, max_length=10)
    compensation_period: CompensationPeriod = "annual"
    excluded_companies: list[str] = Field(default_factory=list)
    excluded_industries: list[str] = Field(default_factory=list)
    excluded_roles: list[str] = Field(default_factory=list)
    excluded_keywords: list[str] = Field(default_factory=list)
    automation_mode: AutomationMode = "review"
    require_approval_before_send: bool = True
    autonomous_enabled: bool = False
    automation_paused: bool = False
    min_match_score_for_auto: int = Field(default=75, ge=0, le=100)


class CareerPreferenceResponse(CareerPreferenceUpdate):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    updated_at: datetime
