import logging
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.models.draft import Draft, DraftStatus
from app.models.draft import ToneEnum
from app.repositories.draft_repository import DraftRepository
from app.repositories.email_repository import EmailRepository
from app.services.ai.openrouter import OpenRouterProvider


logger = logging.getLogger(__name__)


class DraftService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.repo = DraftRepository(db)

    async def get_user_drafts(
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
        logger.info(
            "Fetching user drafts user_id=%s limit=%s offset=%s status_count=%s tone=%s search_present=%s sort_by=%s sort_order=%s",
            user_id,
            limit,
            offset,
            0 if status is None else len(status),
            tone.value if tone else None,
            search is not None,
            sort_by,
            sort_order,
        )
        return await self.repo.list_for_user(
            user_id,
            limit=limit,
            offset=offset,
            status=status,
            tone=tone,
            search=search,
            sort_by=sort_by,
            sort_order=sort_order,
        )

    async def get_user_draft(self, user_id: UUID, draft_id: UUID) -> Draft:
        logger.info("Fetching draft user_id=%s draft_id=%s", user_id, draft_id)
        draft = await self.repo.get_by_id(draft_id)
        if draft is None or draft.user_id != user_id:
            logger.info("Draft not found or unauthorized user_id=%s draft_id=%s", user_id, draft_id)
            raise HTTPException(status_code=404, detail="Draft not found")
        logger.info("Draft fetched user_id=%s draft_id=%s status=%s", user_id, draft_id, draft.status.value)
        return draft

    async def update_content(self, user_id: UUID, draft_id: UUID, content: str) -> Draft:
        logger.info("Updating draft content user_id=%s draft_id=%s", user_id, draft_id)
        draft = await self.get_user_draft(user_id, draft_id)
        draft.content = content
        if draft.status == DraftStatus.PENDING_REVIEW:
            logger.info("Draft in pending review moving to edited user_id=%s draft_id=%s", user_id, draft_id)
            await self.transition(draft, DraftStatus.EDITED, {"reason": "manual_edit"})
        else:
            await self.db.commit()
            await self.db.refresh(draft)
        logger.info("Draft content updated user_id=%s draft_id=%s status=%s", user_id, draft_id, draft.status.value)
        return draft

    async def transition(self, draft: Draft, next_status: DraftStatus, payload: dict | None = None) -> Draft:
        current = draft.status
        logger.info("Transitioning draft draft_id=%s from=%s to=%s", draft.id, current.value, next_status.value)
        draft.status = next_status
        self.db.add(
            AuditLog(
                user_id=draft.user_id,
                draft_id=draft.id,
                event_type="draft_state_transition",
                payload={"from": current.value, "to": next_status.value, **(payload or {})},
            )
        )
        await self.db.commit()
        await self.db.refresh(draft)
        logger.info("Draft transitioned draft_id=%s status=%s", draft.id, draft.status.value)
        return draft

    async def regenerate(
        self,
        user_id: UUID,
        draft_id: UUID,
        tone: ToneEnum | None = None,
        user_preferences: dict | None = None,
        availability_slots: list[dict[str, str]] | None = None,
        custom_feedback: str | None = None,
        current_draft_content: str | None = None,
    ) -> Draft:
        logger.info("Regenerating draft user_id=%s draft_id=%s tone=%s", user_id, draft_id, tone)
        draft = await self.get_user_draft(user_id, draft_id)

        email_repo = EmailRepository(self.db)
        email = await email_repo.get_by_id(draft.email_id)
        if email is None:
            raise HTTPException(status_code=404, detail="Source email not found")

        effective_tone = tone or draft.tone
        signature = (user_preferences or {}).get("signature") if user_preferences else None
        style_samples = await self.repo.list_recent_sent_samples(user_id, limit=5)
        selected_slots = availability_slots or []
        cleaned_custom_feedback = custom_feedback.strip() if isinstance(custom_feedback, str) else None
        if cleaned_custom_feedback == "":
            cleaned_custom_feedback = None
        cleaned_current_draft = current_draft_content.strip() if isinstance(current_draft_content, str) else None
        if cleaned_current_draft == "":
            cleaned_current_draft = None
        rewrite_source_draft = cleaned_current_draft or draft.content
        formatted_slots: list[str] = []
        for slot in selected_slots:
            label = slot.get("label")
            start_at = slot.get("start_at")
            end_at = slot.get("end_at")
            if isinstance(label, str) and label.strip():
                formatted_slots.append(label.strip())
            elif isinstance(start_at, str) and isinstance(end_at, str):
                formatted_slots.append(f"{start_at} to {end_at}")

        ai_provider = OpenRouterProvider()
        content = await ai_provider.generate_reply(
            inbound_subject=email.subject,
            inbound_body=email.body,
            tone=effective_tone,
            style_samples=style_samples,
            signature=signature,
            availability_slots=formatted_slots,
            custom_feedback=cleaned_custom_feedback,
            current_draft_content=rewrite_source_draft,
        )

        previous_tone = draft.tone
        draft.content = content
        draft.tone = effective_tone
        draft.status = DraftStatus.PENDING_REVIEW
        self.db.add(
            AuditLog(
                user_id=draft.user_id,
                draft_id=draft.id,
                event_type="draft_regenerated",
                payload={
                    "previous_tone": previous_tone.value,
                    "new_tone": effective_tone.value,
                    "availability_slot_count": len(formatted_slots),
                    "custom_feedback_present": cleaned_custom_feedback is not None,
                    "current_draft_supplied": cleaned_current_draft is not None,
                },
            )
        )
        await self.db.commit()
        await self.db.refresh(draft)
        logger.info(
            "Draft regenerated user_id=%s draft_id=%s tone=%s", user_id, draft_id, effective_tone.value
        )
        return draft
