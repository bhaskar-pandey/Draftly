from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.models.draft import DraftStatus, ToneEnum


class DraftOut(BaseModel):
    id: UUID
    email_id: UUID
    content: str
    tone: ToneEnum
    status: DraftStatus
    failure_reason: str | None
    created_at: datetime
    updated_at: datetime


class DraftDetailOut(DraftOut):
    user_email: str
    user_name: str | None = None
    sender_raw: str
    sender_email: str | None = None
    sender_name: str | None = None
    email_subject: str
    email_received_at: datetime
    email_body: str


class DraftUpdateRequest(BaseModel):
    content: str


class AvailabilitySlotIn(BaseModel):
    start_at: datetime
    end_at: datetime
    label: str | None = None


class DraftRegenerateRequest(BaseModel):
    tone: ToneEnum | None = None
    availability_slots: list[AvailabilitySlotIn] | None = None
    custom_feedback: str | None = Field(default=None, max_length=2000)
    current_draft_content: str | None = Field(default=None, max_length=20000)


class DraftTransitionResponse(BaseModel):
    id: UUID
    status: DraftStatus
    message: str
