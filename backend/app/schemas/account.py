from pydantic import BaseModel, Field


class OnboardingStep(BaseModel):
    key: str
    title: str
    description: str
    completed: bool
    target_section: str


class GuidanceTopic(BaseModel):
    id: str
    title: str
    summary: str
    key_points: list[str]


class PrivacyNotice(BaseModel):
    collected_data: list[str]
    purpose: str
    controls: list[str]


class OnboardingGuidanceResponse(BaseModel):
    experience_level: str
    completion_percent: int
    tailored_tip: str
    checklist: list[OnboardingStep]
    topics: list[GuidanceTopic]
    privacy_notice: PrivacyNotice


class AccountDeleteRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm_delete: bool = False
