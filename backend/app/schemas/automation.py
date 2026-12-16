from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

TaskType = Literal[
    "discover_jobs",
    "evaluate_pending_jobs",
    "check_freshness",
    "run_autonomous_pipeline",
    "process_followups_and_reminders",
]


class BackgroundTaskCreateRequest(BaseModel):
    task_type: TaskType
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(default=None, max_length=128)
    max_attempts: int = Field(default=3, ge=1, le=10)


class BackgroundTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str | None
    task_type: str
    idempotency_key: str | None
    payload: dict[str, Any]
    status: str
    attempts: int
    max_attempts: int
    run_after: datetime
    locked_by: str | None
    locked_at: datetime | None
    completed_at: datetime | None
    last_error: str | None
    result: dict[str, Any] | None
    created_at: datetime
    updated_at: datetime


class AutomationScheduleCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    task_type: TaskType
    payload: dict[str, Any] = Field(default_factory=dict)
    interval_minutes: int = Field(default=60, ge=5, le=10080)
    enabled: bool = True


class AutomationScheduleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    name: str
    task_type: str
    payload: dict[str, Any]
    interval_minutes: int
    enabled: bool
    last_run_at: datetime | None
    next_run_at: datetime
    created_at: datetime


class WorkerHeartbeatResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    worker_id: str
    status: str
    last_seen_at: datetime
    current_task_id: str | None
    processed_count: int
    details: dict[str, Any]


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    kind: str
    title: str
    message: str
    resource_type: str | None
    resource_id: str | None
    is_read: bool
    created_at: datetime


class AutomationStatusResponse(BaseModel):
    automation_mode: str
    automation_paused: bool
    autonomous_enabled: bool
    queued_tasks: int
    running_tasks: int
    dead_letter_tasks: int
    completed_tasks: int
    unread_notifications: int
    workers: list[WorkerHeartbeatResponse]
