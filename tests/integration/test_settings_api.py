import uuid

import pytest

from app.dependencies import get_current_user
from app.models.user import User


@pytest.mark.asyncio
async def test_preferences_get_and_update(client, db_session) -> None:
    user_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="tester@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
        token_expiry_epoch=9999999999,
        preferences={
            "signature_default": "Best",
            "preferred_tone": "concise",
            "auto_refresh_interval": "15s",
            "allowed_sender_domains": ["Example.COM", " partner.org "],
        },
        is_active=True,
    )
    db_session.add(user)
    await db_session.commit()

    async def override_current_user():
        return user

    from app.main import app

    app.dependency_overrides[get_current_user] = override_current_user

    get_response = await client.get("/api/v1/settings/preferences")
    assert get_response.status_code == 200
    assert get_response.json()["signature_default"] == "Best"
    assert get_response.json()["allowed_sender_domains"] == ["example.com", "partner.org"]

    update_response = await client.put(
        "/api/v1/settings/preferences",
        json={
            "signature_default": "Regards",
            "preferred_tone": "friendly",
            "auto_refresh_interval": "30s",
            "allowed_sender_domains": ["Team.io", "team.io", " vendor.net "],
        },
    )
    assert update_response.status_code == 200
    assert update_response.json()["preferred_tone"] == "friendly"
    assert update_response.json()["allowed_sender_domains"] == ["team.io", "vendor.net"]
