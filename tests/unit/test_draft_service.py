import uuid

import pytest
from fastapi import HTTPException

from app.models.draft import Draft, DraftStatus, ToneEnum
from app.services.draft_service import DraftService


@pytest.mark.asyncio
async def test_invalid_transition_raises(db_session) -> None:
    service = DraftService(db_session)
    draft = Draft(
        user_id=uuid.uuid4(),
        email_id=uuid.uuid4(),
        content="x",
        tone=ToneEnum.FRIENDLY,
        status=DraftStatus.SENT,
    )
    db_session.add(draft)
    await db_session.commit()
    await db_session.refresh(draft)

    with pytest.raises(HTTPException):
        await service.transition(draft, DraftStatus.APPROVED)


@pytest.mark.asyncio
async def test_valid_transition(db_session) -> None:
    service = DraftService(db_session)
    draft = Draft(
        user_id=uuid.uuid4(),
        email_id=uuid.uuid4(),
        content="x",
        tone=ToneEnum.FRIENDLY,
        status=DraftStatus.PENDING_REVIEW,
    )
    db_session.add(draft)
    await db_session.commit()
    await db_session.refresh(draft)

    updated = await service.transition(draft, DraftStatus.APPROVED)
    assert updated.status == DraftStatus.APPROVED
