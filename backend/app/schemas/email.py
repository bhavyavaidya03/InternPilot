from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

DraftType = Literal["application", "follow_up", "custom"]
TemplateKey = Literal[
    "ats_direct_application",
    "internship_inquiry",
    "experienced_referral_outreach",
    "follow_up_polite",
]


class GmailStatusResponse(BaseModel):
    configured: bool
    connected: bool
    status: str
    account_email: str | None = None
    scopes: list[str] = Field(default_factory=list)
    setup_instructions: str | None = None


class GmailAuthorizeResponse(BaseModel):
    authorization_url: str


class EmailTemplateInfo(BaseModel):
    key: str
    name: str
    description: str
    draft_type: str


class EmailDraftGenerateRequest(BaseModel):
    job_listing_id: str | None = None
    application_id: str | None = None
    recruiter_contact_id: str | None = None
    resume_id: str | None = None
    draft_type: DraftType = "application"
    template_key: TemplateKey = "ats_direct_application"
    recipient_email: EmailStr | None = None
    custom_note: str | None = Field(default=None, max_length=1500)


class EmailDraftUpdateRequest(BaseModel):
    recipient_email: EmailStr | None = None
    subject: str | None = Field(default=None, min_length=1, max_length=300)
    body: str | None = Field(default=None, min_length=1, max_length=20000)
    resume_id: str | None = None


class EmailDraftSendRequest(BaseModel):
    user_approved_send: bool = False
    confirm_unverified_recipient: bool = False
    idempotency_key: str | None = Field(default=None, max_length=128)


class EmailDraftResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    application_id: str | None
    job_listing_id: str | None
    recruiter_contact_id: str | None
    resume_id: str | None
    draft_type: str
    template_key: str
    recipient_email: str | None
    recipient_verification_status: str
    subject: str
    body: str
    attachment_filename: str | None
    status: str
    user_approved_send: bool
    gmail_draft_id: str | None
    gmail_message_id: str | None
    gmail_thread_id: str | None
    sent_at: datetime | None
    error_message: str | None
    mailto_url: str | None = None
    created_at: datetime
    updated_at: datetime
