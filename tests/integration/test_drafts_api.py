import uuid
from datetime import datetime, timezone

import pytest

from app.dependencies import get_current_user
from app.models.draft import Draft, DraftStatus, ToneEnum
from app.models.email import Email
from app.models.user import User
from app.repositories.draft_repository import DraftRepository


@pytest.mark.asyncio
async def test_drafts_list_and_update_flow(client, db_session) -> None:
    user_id = uuid.uuid4()
    draft_id = uuid.uuid4()
    email_id = uuid.uuid4()

    user = User(
        id=user_id,
        email="tester@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
        token_expiry_epoch=9999999999,
        preferences={},
        is_active=True,
    )
    db_session.add(user)

    draft = Draft(
        id=draft_id,
        user_id=user_id,
        email_id=email_id,
        content="Initial draft",
        tone=ToneEnum.FRIENDLY,
        status=DraftStatus.PENDING_REVIEW,
    )
    db_session.add(draft)
    await db_session.commit()

    async def override_current_user():
        return user

    from app.main import app

    app.dependency_overrides[get_current_user] = override_current_user

    list_response = await client.get("/api/v1/drafts")
    assert list_response.status_code == 200
    assert len(list_response.json()) == 1

    detail_response = await client.get(f"/api/v1/drafts/{draft_id}")
    assert detail_response.status_code == 200

    update_response = await client.put(
        f"/api/v1/drafts/{draft_id}", json={"content": "Edited draft body"}
    )
    assert update_response.status_code == 200
    assert update_response.json()["status"] == DraftStatus.EDITED.value

    approve_response = await client.post(f"/api/v1/drafts/{draft_id}/approve")
    assert approve_response.status_code == 200
    assert approve_response.json()["status"] == DraftStatus.APPROVED.value

    repo = DraftRepository(db_session)
    persisted = await repo.get_by_id(draft_id)
    assert persisted is not None
    assert persisted.status == DraftStatus.APPROVED


@pytest.mark.asyncio
async def test_drafts_list_supports_filters_search_and_pagination(client, db_session) -> None:
    user_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="tester@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
        token_expiry_epoch=9999999999,
        preferences={},
        is_active=True,
    )
    db_session.add(user)

    email_1 = Email(
        id=uuid.uuid4(),
        user_id=user_id,
        gmail_message_id="gmail-1",
        thread_id="thread-1",
        sender="sender@example.com",
        subject="Need approval on invoice",
        body="Please approve this invoice.",
        received_at=datetime(2026, 5, 15, 0, 0, tzinfo=timezone.utc),
    )
    email_2 = Email(
        id=uuid.uuid4(),
        user_id=user_id,
        gmail_message_id="gmail-2",
        thread_id="thread-2",
        sender="sender@example.com",
        subject="Quick follow up",
        body="Just checking in.",
        received_at=datetime(2026, 5, 15, 1, 0, tzinfo=timezone.utc),
    )
    db_session.add_all([email_1, email_2])

    draft_1 = Draft(
        id=uuid.uuid4(),
        user_id=user_id,
        email_id=email_1.id,
        content="Please approve the invoice.",
        tone=ToneEnum.FORMAL,
        status=DraftStatus.PENDING_REVIEW,
    )
    draft_2 = Draft(
        id=uuid.uuid4(),
        user_id=user_id,
        email_id=email_2.id,
        content="Friendly follow up draft",
        tone=ToneEnum.FRIENDLY,
        status=DraftStatus.APPROVED,
    )
    draft_3 = Draft(
        id=uuid.uuid4(),
        user_id=user_id,
        email_id=email_2.id,
        content="Another approved follow up",
        tone=ToneEnum.FRIENDLY,
        status=DraftStatus.APPROVED,
    )
    db_session.add_all([draft_1, draft_2, draft_3])
    await db_session.commit()

    async def override_current_user():
        return user

    from app.main import app

    app.dependency_overrides[get_current_user] = override_current_user

    filtered_response = await client.get("/api/v1/drafts?status=APPROVED&tone=friendly&search=follow")
    assert filtered_response.status_code == 200
    filtered_json = filtered_response.json()
    assert len(filtered_json) == 2
    assert all(item["status"] == DraftStatus.APPROVED.value for item in filtered_json)
    assert all(item["tone"] == ToneEnum.FRIENDLY.value for item in filtered_json)

    paged_response = await client.get("/api/v1/drafts?limit=1&offset=1&sort_by=updated_at&sort_order=desc")
    assert paged_response.status_code == 200
    assert len(paged_response.json()) == 1
