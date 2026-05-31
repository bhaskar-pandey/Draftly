from __future__ import annotations

import logging

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.settings import PreferencesResponse, PreferencesUpdateRequest

router = APIRouter(prefix="/settings")
logger = logging.getLogger(__name__)

_DEFAULT_PREFERENCES = {
    "signature_default": "",
    "preferred_tone": "formal",
    "auto_refresh_interval": "off",
    "allowed_sender_domains": [],
}


def _normalize_preferences(raw_preferences: dict | None) -> dict:
    preferences = dict(_DEFAULT_PREFERENCES)
    if raw_preferences:
        preferences.update({key: value for key, value in raw_preferences.items() if key in preferences and value is not None})
    domains = preferences.get("allowed_sender_domains", [])
    if not isinstance(domains, list):
        domains = []
    normalized_domains: list[str] = []
    for domain in domains:
        if not isinstance(domain, str):
            continue
        cleaned = domain.strip().lower()
        if cleaned and cleaned not in normalized_domains:
            normalized_domains.append(cleaned)
    preferences["allowed_sender_domains"] = normalized_domains
    return preferences


@router.get("/preferences", response_model=PreferencesResponse)
async def get_preferences(
    current_user: User = Depends(get_current_user),
) -> PreferencesResponse:
    logger.info("Preferences requested user_id=%s", current_user.id)
    preferences = _normalize_preferences(current_user.preferences)
    logger.info("Preferences returned user_id=%s", current_user.id)
    return PreferencesResponse(**preferences)


@router.put("/preferences", response_model=PreferencesResponse)
async def update_preferences(
    request: PreferencesUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PreferencesResponse:
    logger.info("Preferences update requested user_id=%s", current_user.id)
    preferences = _normalize_preferences(current_user.preferences)
    update_payload = request.model_dump(exclude_none=True)
    logger.info(f"Request received is: {update_payload}")
    logger.info(f"Current preferences before update: {preferences}")
    preferences.update(update_payload)
    current_user.preferences = preferences
    db.add(current_user)
    await db.commit()
    await db.refresh(current_user)
    logger.info("Preferences updated user_id=%s", current_user.id)
    return PreferencesResponse(**preferences)
