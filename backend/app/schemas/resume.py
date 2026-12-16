from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ResumeUpdateRequest(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=150)
    is_primary: bool | None = None


class ResumeSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    label: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    version: int
    is_primary: bool
    parse_status: str
    parsed_data: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ResumeDetailResponse(ResumeSummaryResponse):
    extracted_text: str
