import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import create_access_token
from app.dependencies import get_current_user, get_db
from app.models.user import User
from app.schemas.auth import LogoutResponse, OAuthLoginResponse, TokenResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/google")
logger = logging.getLogger(__name__)


@router.post("/login", response_model=OAuthLoginResponse)
async def google_login(
    db: AsyncSession = Depends(get_db),
    redirect_uri: str | None = Query(default=None),
) -> OAuthLoginResponse:
    logger.info("Google login requested redirect_uri=%s", redirect_uri or "<env-default>")
    service = AuthService(db)
    try:
        auth_url, state, resolved_redirect_uri = service.build_google_login_url(redirect_uri)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await service.store_oauth_state(state, resolved_redirect_uri)
    logger.info("Google login url generated state_prefix=%s redirect_uri=%s", state[:8], resolved_redirect_uri)
    return OAuthLoginResponse(authorization_url=auth_url, state=state)


async def _handle_google_callback(code: str, state: str, db: AsyncSession) -> TokenResponse:
    logger.info("Google callback received state_prefix=%s", state[:8])
    service = AuthService(db)
    is_valid, resolved_redirect_uri = await service.consume_oauth_state(state)
    if not is_valid:
        logger.info("Google callback rejected invalid_state state_prefix=%s", state[:8])
        raise HTTPException(status_code=400, detail="Invalid oauth state")

    logger.info("Exchanging Google authorization code for tokens")
    token_payload = await service.exchange_code_for_tokens(code, redirect_uri=resolved_redirect_uri)
    user = await service.create_or_update_user_from_google(token_payload)
    logger.info("Google user authenticated email=%s", user.email)

    jwt_token = create_access_token(str(user.id))
    logger.info("JWT access token created email=%s", user.email)
    return TokenResponse(access_token=jwt_token, user_email=user.email)


@router.get("/callback", response_model=TokenResponse)
async def google_callback_get(
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    return await _handle_google_callback(code, state, db)


@router.post("/callback", response_model=TokenResponse)
async def google_callback_post(
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> TokenResponse:
    return await _handle_google_callback(code, state, db)


@router.post("/logout", response_model=LogoutResponse)
async def logout(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> LogoutResponse:
    logger.info("Logout requested user_id=%s email=%s", current_user.id, current_user.email)
    service = AuthService(db)
    await service.revoke_google_token(current_user)
    logger.info("Logout completed user_id=%s email=%s", current_user.id, current_user.email)
    return LogoutResponse(message="Logout successful")
