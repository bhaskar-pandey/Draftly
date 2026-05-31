from types import SimpleNamespace

import pytest


@pytest.mark.asyncio
async def test_google_login_returns_auth_url(client, monkeypatch) -> None:
    from app.api.v1 import auth as auth_module

    async def fake_store_state(self, state: str, ttl_seconds: int = 600) -> None:
        return None

    monkeypatch.setattr(auth_module.AuthService, "store_oauth_state", fake_store_state)

    response = await client.post("/api/v1/auth/google/login")
    assert response.status_code == 200
    payload = response.json()
    assert "authorization_url" in payload
    assert "state" in payload


@pytest.mark.asyncio
async def test_google_callback_returns_jwt(client, monkeypatch) -> None:
    from app.api.v1 import auth as auth_module

    async def fake_store_state(self, state: str, ttl_seconds: int = 600) -> None:
        return None

    async def fake_consume_state(self, state: str) -> bool:
        return True

    monkeypatch.setattr(auth_module.AuthService, "store_oauth_state", fake_store_state)
    monkeypatch.setattr(auth_module.AuthService, "consume_oauth_state", fake_consume_state)

    login_response = await client.post("/api/v1/auth/google/login")
    state = login_response.json()["state"]

    async def fake_exchange(self, code: str) -> dict:
        return {"access_token": "acc", "refresh_token": "ref", "expires_in": 3600}

    async def fake_create_or_update(self, token_payload: dict):
        return SimpleNamespace(id="11111111-1111-1111-1111-111111111111", email="user@example.com")

    monkeypatch.setattr(auth_module.AuthService, "exchange_code_for_tokens", fake_exchange)
    monkeypatch.setattr(auth_module.AuthService, "create_or_update_user_from_google", fake_create_or_update)

    callback_response = await client.post(
        f"/api/v1/auth/google/callback?code=test-code&state={state}"
    )
    assert callback_response.status_code == 200
    callback_payload = callback_response.json()
    assert callback_payload["token_type"] == "bearer"
    assert callback_payload["user_email"] == "user@example.com"
    assert callback_payload["access_token"]
