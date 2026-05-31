from uuid import UUID

from sqlalchemy import desc, select
from sqlalchemy import asc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.draft import Draft, DraftStatus, ToneEnum
from app.models.email import Email
from app.repositories.base import BaseRepository


class DraftRepository(BaseRepository[Draft]):
    def __init__(self, db: AsyncSession) -> None:
        super().__init__(db, Draft)

    async def list_for_user(
        self,
        user_id: UUID,
        limit: int = 50,
        offset: int = 0,
        status: list[DraftStatus] | None = None,
        tone: ToneEnum | None = None,
        search: str | None = None,
        sort_by: str = "updated_at",
        sort_order: str = "desc",
    ) -> list[Draft]:
        query = select(Draft).where(Draft.user_id == user_id)

        if status:
            query = query.where(Draft.status.in_(status))

        if tone is not None:
            query = query.where(Draft.tone == tone)

        if search:
            search_term = f"%{search.strip()}%"
            query = query.join(Email, Email.id == Draft.email_id).where(
                Draft.content.ilike(search_term) | Email.subject.ilike(search_term)
            )

        sort_column = getattr(Draft, sort_by, Draft.updated_at)
        order_clause = desc(sort_column) if sort_order.lower() == "desc" else asc(sort_column)

        result = await self.db.execute(query.order_by(order_clause).limit(limit).offset(offset))
        return list(result.scalars().all())

    async def list_recent_sent_samples(self, user_id: UUID, limit: int = 5) -> list[str]:
        result = await self.db.execute(
            select(Draft.content)
            .where(Draft.user_id == user_id, Draft.status == DraftStatus.SENT)
            .order_by(desc(Draft.updated_at))
            .limit(limit)
        )
        return [row[0] for row in result.all() if row[0]]
