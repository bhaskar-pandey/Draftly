from datetime import datetime

from pydantic import BaseModel


class CalendarSlot(BaseModel):
    start_at: datetime
    end_at: datetime
    label: str


class CalendarAvailabilityResponse(BaseModel):
    timezone: str
    working_days: int
    start_hour: int
    end_hour: int
    slot_minutes: int
    window_start: datetime
    window_end: datetime
    available_slots: list[CalendarSlot]
