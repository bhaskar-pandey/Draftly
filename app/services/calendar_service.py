from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.schemas.calendar import CalendarAvailabilityResponse, CalendarSlot
from app.services.auth_service import AuthService


class CalendarService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.auth_service = AuthService(db)

    @staticmethod
    def _next_workdays(start_date: date, count: int) -> list[date]:
        days: list[date] = []
        cursor = start_date
        while len(days) < count:
            if cursor.weekday() < 5:
                days.append(cursor)
            cursor += timedelta(days=1)
        return days

    @staticmethod
    def _merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
        if not intervals:
            return []
        intervals.sort(key=lambda item: item[0])
        merged: list[tuple[datetime, datetime]] = [intervals[0]]
        for start, end in intervals[1:]:
            last_start, last_end = merged[-1]
            if start <= last_end:
                merged[-1] = (last_start, max(last_end, end))
            else:
                merged.append((start, end))
        return merged

    @staticmethod
    def _to_slot_label(start_at: datetime, end_at: datetime) -> str:
        return f"{start_at.strftime('%a %b %d, %I:%M %p')} - {end_at.strftime('%I:%M %p')}"

    async def availability(
        self,
        user: User,
        *,
        working_days: int = 5,
        start_hour: int = 9,
        end_hour: int = 18,
        slot_minutes: int = 30,
        timezone_name: str = "UTC",
    ) -> CalendarAvailabilityResponse:
        if end_hour <= start_hour:
            raise HTTPException(status_code=400, detail="end_hour must be greater than start_hour")
        if working_days < 1 or working_days > 14:
            raise HTTPException(status_code=400, detail="working_days must be between 1 and 14")
        if slot_minutes < 15 or slot_minutes > 120:
            raise HTTPException(status_code=400, detail="slot_minutes must be between 15 and 120")

        try:
            tz = ZoneInfo(timezone_name)
        except ZoneInfoNotFoundError as exc:
            raise HTTPException(status_code=400, detail=f"Unknown timezone '{timezone_name}'") from exc

        now_local = datetime.now(tz)
        workdays = self._next_workdays(now_local.date(), working_days)

        # Build daily working windows; for today, do not include slots in the past.
        daily_windows: list[tuple[datetime, datetime]] = []
        for workday in workdays:
            day_start = datetime.combine(workday, time(hour=start_hour, tzinfo=tz))
            day_end = datetime.combine(workday, time(hour=end_hour, tzinfo=tz))
            if workday == now_local.date() and now_local > day_start:
                day_start = now_local
            if day_start < day_end:
                daily_windows.append((day_start, day_end))

        if not daily_windows:
            raise HTTPException(status_code=400, detail="No working windows available for requested range")

        window_start = daily_windows[0][0]
        window_end = daily_windows[-1][1]

        headers = {
            "Authorization": f"Bearer {await self.auth_service.ensure_valid_access_token(user)}",
            "Accept": "application/json",
        }

        async with httpx.AsyncClient(timeout=30) as client:
            freebusy_payload = {
                "timeMin": window_start.isoformat(),
                "timeMax": window_end.isoformat(),
                "timeZone": timezone_name,
                "items": [{"id": "primary"}],
            }
            response = await client.post(
                "https://www.googleapis.com/calendar/v3/freeBusy",
                headers=headers,
                json=freebusy_payload,
            )
            if response.status_code == 401:
                headers["Authorization"] = (
                    f"Bearer {await self.auth_service.ensure_valid_access_token(user, force_refresh=True)}"
                )
                response = await client.post(
                    "https://www.googleapis.com/calendar/v3/freeBusy",
                    headers=headers,
                    json=freebusy_payload,
                )
            if response.status_code == 403:
                raise HTTPException(
                    status_code=403,
                    detail=(
                        "Google Calendar access denied. Ensure calendar.readonly scope is granted and re-authenticate."
                    ),
                )
            response.raise_for_status()
            payload = response.json()

        busy_raw = payload.get("calendars", {}).get("primary", {}).get("busy", [])
        busy_intervals: list[tuple[datetime, datetime]] = []
        for interval in busy_raw:
            start_at = datetime.fromisoformat(interval["start"].replace("Z", "+00:00")).astimezone(tz)
            end_at = datetime.fromisoformat(interval["end"].replace("Z", "+00:00")).astimezone(tz)
            if start_at < end_at:
                busy_intervals.append((start_at, end_at))

        available_slots: list[CalendarSlot] = []
        slot_delta = timedelta(minutes=slot_minutes)

        for day_start, day_end in daily_windows:
            overlaps: list[tuple[datetime, datetime]] = []
            for busy_start, busy_end in busy_intervals:
                overlap_start = max(day_start, busy_start)
                overlap_end = min(day_end, busy_end)
                if overlap_start < overlap_end:
                    overlaps.append((overlap_start, overlap_end))

            merged_busy = self._merge_intervals(overlaps)
            free_blocks: list[tuple[datetime, datetime]] = []
            cursor = day_start
            for busy_start, busy_end in merged_busy:
                if cursor < busy_start:
                    free_blocks.append((cursor, busy_start))
                cursor = max(cursor, busy_end)
            if cursor < day_end:
                free_blocks.append((cursor, day_end))

            for free_start, free_end in free_blocks:
                slot_cursor = free_start
                while slot_cursor + slot_delta <= free_end:
                    slot_end = slot_cursor + slot_delta
                    available_slots.append(
                        CalendarSlot(
                            start_at=slot_cursor,
                            end_at=slot_end,
                            label=self._to_slot_label(slot_cursor, slot_end),
                        )
                    )
                    slot_cursor = slot_end

        return CalendarAvailabilityResponse(
            timezone=timezone_name,
            working_days=working_days,
            start_hour=start_hour,
            end_hour=end_hour,
            slot_minutes=slot_minutes,
            window_start=window_start,
            window_end=window_end,
            available_slots=available_slots,
        )
