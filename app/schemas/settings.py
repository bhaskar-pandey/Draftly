from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PreferencesUpdateRequest(BaseModel):
    signature_default: str | None = Field(default=None, max_length=2000)
    preferred_tone: Literal["formal", "concise", "friendly"] | None = None
    auto_refresh_interval: Literal["off", "15s", "30s", "60s"] | None = None
    allowed_sender_domains: list[str] | None = None


class PreferencesResponse(BaseModel):
    signature_default: str = ""
    preferred_tone: Literal["formal", "concise", "friendly"] = "formal"
    auto_refresh_interval: Literal["off", "15s", "30s", "60s"] = "off"
    allowed_sender_domains: list[str] = []
