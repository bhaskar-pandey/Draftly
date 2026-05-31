from __future__ import annotations

from pydantic import BaseModel


class TaskStatusResponse(BaseModel):
    task_id: str
    state: str
    is_ready: bool
    is_successful: bool
    result: str | None = None
    details: str | None = None
