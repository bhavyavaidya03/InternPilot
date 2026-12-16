from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

ContactType = Literal[
    "hr",
    "recruiter",
    "talent_acquisition",
    "hiring_manager",
    "general_careers",
]
ContactVerificationStatus = Literal[
    "verified_official",
    "public_unverified",
    "inferred_unverified",
]


class CompanyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website_url: str | None = Field(default=None, max_length=500)
    careers_url: str | None = Field(default=None, max_length=500)
    industry: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=2000)


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    normalized_name: str
    website_url: str | None
    careers_url: str | None
    domain: str | None
    industry: str | None
    description: str | None
    verification_notes: str | None
    created_at: datetime
    updated_at: datetime


class RecruiterContactCreateRequest(BaseModel):
    company_id: str
    job_listing_id: str | None = None
    full_name: str | None = Field(default=None, max_length=150)
    role_title: str | None = Field(default=None, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=50)
    contact_type: ContactType = "recruiter"
    source_url: str | None = Field(default=None, max_length=1000)
    verification_status: ContactVerificationStatus = "public_unverified"
    confidence_notes: str | None = Field(default=None, max_length=1000)


class RecruiterContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    company_id: str
    job_listing_id: str | None
    full_name: str | None
    role_title: str | None
    email: str | None
    phone: str | None
    contact_type: str
    source_url: str | None
    discovery_date: datetime
    verification_status: str
    confidence_notes: str | None
    created_at: datetime


class ContactDiscoveryRequest(BaseModel):
    target_url: str | None = Field(default=None, max_length=500)


class ContactDiscoveryResponse(BaseModel):
    company_id: str
    urls_checked: list[str]
    contacts_found: list[RecruiterContactResponse]
    message: str
