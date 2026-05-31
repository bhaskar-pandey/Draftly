from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.calendar import CalendarAvailabilityResponse
from app.services.calendar_service import CalendarService

router = APIRouter(prefix="/calendar")
logger = logging.getLogger(__name__)


@router.get("/availability", response_model=CalendarAvailabilityResponse)
async def get_availability(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    working_days: int = Query(default=5, ge=1, le=14),
    start_hour: int = Query(default=9, ge=0, le=23),
    end_hour: int = Query(default=18, ge=1, le=23),
    slot_minutes: int = Query(default=30, ge=15, le=120),
    timezone: str = Query(default="UTC"),
) -> CalendarAvailabilityResponse:
    logger.info(
        "Calendar availability requested user_id=%s working_days=%s start_hour=%s end_hour=%s slot_minutes=%s timezone=%s",
        current_user.id,
        working_days,
        start_hour,
        end_hour,
        slot_minutes,
        timezone,
    )
    service = CalendarService(db)
    response = await service.availability(
        current_user,
        working_days=working_days,
        start_hour=start_hour,
        end_hour=end_hour,
        slot_minutes=slot_minutes,
        timezone_name=timezone,
    )
    logger.info(
        "Calendar availability computed user_id=%s slot_count=%s",
        current_user.id,
        len(response.available_slots),
    )
    return response
