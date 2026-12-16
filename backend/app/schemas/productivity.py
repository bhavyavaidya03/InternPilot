from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TaskPriority = Literal["critical", "high", "medium", "low"]
TaskStatus = Literal["todo", "in_progress", "completed"]
TaskRecurrence = Literal["none", "daily", "weekly"]


class FollowUpScheduleRequest(BaseModel):
    application_id: str
    interval_days: int = Field(default=7, ge=1, le=60)


class FollowUpSendRequest(BaseModel):
    user_approved_send: bool = False
    outcome_notes: str | None = Field(default=None, max_length=1000)


class FollowUpResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    application_id: str
    email_draft_id: str | None
    sequence_number: int
    interval_days: int
    scheduled_for: datetime
    status: str
    cancel_reason: str | None
    sent_at: datetime | None
    outcome_notes: str | None
    created_at: datetime


class TaskCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    priority: TaskPriority = "medium"
    due_at: datetime | None = None
    remind_at: datetime | None = None
    recurrence: TaskRecurrence = "none"
    application_id: str | None = None
    job_listing_id: str | None = None
    depends_on_task_id: str | None = None


class TaskUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    priority: TaskPriority | None = None
    status: TaskStatus | None = None
    due_at: datetime | None = None
    remind_at: datetime | None = None
    recurrence: TaskRecurrence | None = None


class TaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    application_id: str | None
    job_listing_id: str | None
    depends_on_task_id: str | None
    title: str
    description: str | None
    priority: str
    status: str
    due_at: datetime | None
    remind_at: datetime | None
    reminder_sent: bool
    recurrence: str
    completed_at: datetime | None
    is_blocked: bool = False
    created_at: datetime
    updated_at: datetime


class FocusSessionStartRequest(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    planned_minutes: int = Field(default=25, ge=5, le=180)
    strict_mode: bool = False
    task_id: str | None = None


class FocusSessionStopRequest(BaseModel):
    outcome: Literal["completed", "exited_early"] = "completed"
    confirm_early_exit: bool = False
    exit_reason: str | None = Field(default=None, max_length=500)


class FocusSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    task_id: str | None
    title: str
    planned_minutes: int
    strict_mode: bool
    status: str
    started_at: datetime
    ends_at: datetime
    ended_at: datetime | None
    exit_reason: str | None


class ProductivitySummaryResponse(BaseModel):
    tasks_total: int
    tasks_completed_today: int
    tasks_completed_week: int
    tasks_overdue: int
    focus_minutes_today: int
    focus_minutes_week: int
    pending_follow_ups: int
