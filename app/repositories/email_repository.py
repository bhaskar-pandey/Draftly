from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email import Email
from app.repositories.base import BaseRepository


class EmailRepository(BaseRepository[Email]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, Email)

    async def list_for_user(self, user_id: UUID, limit: int = 50) -> list[Email]:
        result = await self.db.execute(
            select(Email)
            .where(Email.user_id == user_id)
            .order_by(desc(Email.received_at))
            .limit(limit)
        )
        return list(result.scalars().all())

    async def get_by_gmail_message_id(self, user_id: UUID, gmail_message_id: str) -> Email | None:
        result = await self.db.execute(
            select(Email).where(Email.user_id == user_id, Email.gmail_message_id == gmail_message_id)
        )
        return result.scalar_one_or_none()
