from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr


class EmailOut(BaseModel):
    id: UUID
    gmail_message_id: str
    thread_id: str
    sender: EmailStr | str
    subject: str
    body: str
    received_at: datetime


class SyncEmailsResponse(BaseModel):
    task_id: str
    message: str
