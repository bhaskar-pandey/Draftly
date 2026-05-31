import logging
import json
import re
import secrets
from datetime import UTC, datetime
from urllib.parse import urlencode
from urllib.parse import urlparse

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.core.redis_client import get_redis
from app.core.security import decrypt_token, encrypt_token
from app.models.user import User
from app.repositories.user_repository import UserRepository

settings = get_settings()
logger = logging.getLogger(__name__)


class AuthService:
    def __init__(self, db: AsyncSession, redis: Redis | None = None) -> None:
        self.db = db
        self.user_repo = UserRepository(db)
        self.redis = redis or get_redis()

    @staticmethod
    def _normalize_redirect_uri(redirect_uri: str | None) -> str:
        resolved = (redirect_uri or settings.google_redirect_uri).strip()
        parsed = urlparse(resolved)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("Invalid redirect_uri. Must be an absolute http/https URL.")
        return resolved

    def build_google_login_url(self, redirect_uri: str | None = None) -> tuple[str, str, str]:
        state = secrets.token_urlsafe(24)
        resolved_redirect_uri = self._normalize_redirect_uri(redirect_uri)
        normalized_scopes = " ".join(
            scope for scope in re.split(r"[\s,]+", settings.google_scopes.strip()) if scope
        )
        query = urlencode(
            {
                "client_id": settings.google_client_id,
                "redirect_uri": resolved_redirect_uri,
                "response_type": "code",
                "scope": normalized_scopes,
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            }
        )
        logger.info("Google login url built state_prefix=%s redirect_uri=%s", state[:8], resolved_redirect_uri)
        return f"https://accounts.google.com/o/oauth2/v2/auth?{query}", state, resolved_redirect_uri

    async def store_oauth_state(
        self, state: str, redirect_uri: str | None = None, ttl_seconds: int = 600
    ) -> None:
        key = f"oauth_state:{state}"
        payload = {"redirect_uri": self._normalize_redirect_uri(redirect_uri)}
        await self.redis.set(key, json.dumps(payload), ex=ttl_seconds, nx=True)
        logger.info(
            "Stored oauth state state_prefix=%s ttl_seconds=%s redirect_uri=%s",
            state[:8],
            ttl_seconds,
            payload["redirect_uri"],
        )

    async def consume_oauth_state(self, state: str) -> tuple[bool, str]:
        key = f"oauth_state:{state}"
        value = await self.redis.getdel(key)
        if value is None:
            logger.info("Consumed oauth state state_prefix=%s valid=%s", state[:8], False)
            return False, settings.google_redirect_uri

        decoded = value.decode() if isinstance(value, (bytes, bytearray)) else str(value)
        redirect_uri = settings.google_redirect_uri
        try:
            payload = json.loads(decoded)
            if isinstance(payload, dict) and isinstance(payload.get("redirect_uri"), str):
                redirect_uri = self._normalize_redirect_uri(payload["redirect_uri"])
        except (json.JSONDecodeError, ValueError):
            # Backward compatibility with legacy value "1"
            redirect_uri = settings.google_redirect_uri

        logger.info(
            "Consumed oauth state state_prefix=%s valid=%s redirect_uri=%s",
            state[:8],
            True,
            redirect_uri,
        )
        return True, redirect_uri

    async def exchange_code_for_tokens(self, code: str, redirect_uri: str | None = None) -> dict:
        resolved_redirect_uri = self._normalize_redirect_uri(redirect_uri)
        logger.info("Exchanging authorization code for tokens redirect_uri=%s", resolved_redirect_uri)
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "redirect_uri": resolved_redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            response.raise_for_status()
            logger.info("Authorization code exchanged for tokens")
            return response.json()

    async def refresh_access_token(self, refresh_token: str) -> dict:
        logger.info("Refreshing access token")
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
            response.raise_for_status()
            logger.info("Access token refreshed")
            return response.json()

    async def fetch_google_userinfo(self, access_token: str) -> dict:
        logger.info("Fetching Google user info")
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                "https://www.googleapis.com/oauth2/v2/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            logger.info("Google user info fetched %s", response.json())
            return response.json()

    async def create_or_update_user_from_google(self, token_payload: dict) -> User:
        access_token = token_payload["access_token"]
        refresh_token = token_payload.get("refresh_token")
        expires_in = int(token_payload.get("expires_in", 3600))

        user_info = await self.fetch_google_userinfo(access_token)
        email = user_info["email"]
        logger.info("Processing Google user email=%s", email)
        logger.info(
            "Google token payload received email=%s has_refresh_token=%s token_suffix=%s",
            email,
            bool(refresh_token),
            access_token[-8:] if len(access_token) >= 8 else "short",
        )

        user = await self.user_repo.get_by_email(email)
        expiry_epoch = int(datetime.now(UTC).timestamp()) + expires_in

        if user is None:
            logger.info("Creating new user from Google login email=%s", email)
            user = User(
                email=email,
                encrypted_access_token=encrypt_token(access_token),
                encrypted_refresh_token=encrypt_token(refresh_token or access_token),
                token_expiry_epoch=expiry_epoch,
                preferences={"signature": ""},
                is_active=True,
            )
            return await self.user_repo.create(user)

        user.encrypted_access_token = encrypt_token(access_token)
        if refresh_token:
            user.encrypted_refresh_token = encrypt_token(refresh_token)
        user.token_expiry_epoch = expiry_epoch
        user.is_active = True
        await self.db.commit()
        await self.db.refresh(user)
        logger.info("Updated existing user from Google login email=%s", email)
        return user

    async def ensure_valid_access_token(self, user: User, force_refresh: bool = False) -> str:
        now_epoch = int(datetime.now(UTC).timestamp())
        token_is_fresh = now_epoch < (user.token_expiry_epoch - 60)
        if token_is_fresh and not force_refresh:
            logger.info("Access token still valid user_id=%s force_refresh=%s", user.id, force_refresh)
            return decrypt_token(user.encrypted_access_token)

        logger.info("Refreshing access token for user_id=%s force_refresh=%s", user.id, force_refresh)
        refresh_token = decrypt_token(user.encrypted_refresh_token)
        refreshed = await self.refresh_access_token(refresh_token)

        new_access_token = refreshed["access_token"]
        expires_in = int(refreshed.get("expires_in", 3600))
        user.encrypted_access_token = encrypt_token(new_access_token)
        if "refresh_token" in refreshed and refreshed["refresh_token"]:
            user.encrypted_refresh_token = encrypt_token(refreshed["refresh_token"])
        user.token_expiry_epoch = now_epoch + expires_in
        user.is_active = True
        await self.db.commit()
        await self.db.refresh(user)
        logger.info("Access token refreshed and stored user_id=%s", user.id)
        return new_access_token

    async def revoke_google_token(self, user: User) -> None:
        logger.info("Revoking Google token user_id=%s email=%s", user.id, user.email)
        token = await self.ensure_valid_access_token(user)
        async with httpx.AsyncClient(timeout=30) as client:
            await client.post(
                "https://oauth2.googleapis.com/revoke",
                params={"token": token},
                headers={"content-type": "application/x-www-form-urlencoded"},
            )

        user.is_active = False
        await self.db.commit()
        logger.info("Google token revoked user_id=%s email=%s", user.id, user.email)
