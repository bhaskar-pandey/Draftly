import logging

from app.models.draft import Draft, DraftStatus
from app.models.email import Email
from app.models.user import User
from app.services.gmail_service import GmailService


logger = logging.getLogger(__name__)


class DispatchService:
    def __init__(self, gmail_service: GmailService) -> None:
        self.gmail_service = gmail_service

    async def dispatch_approved_draft(self, user: User, draft: Draft, source_email: Email) -> dict:
        if draft.status != DraftStatus.APPROVED:
            logger.info("Dispatch rejected draft not approved draft_id=%s status=%s", draft.id, draft.status.value)
            raise ValueError("Only approved drafts can be dispatched")

        logger.info("Dispatching approved draft draft_id=%s user_id=%s email_id=%s", draft.id, user.id, source_email.id)
        subject = source_email.subject
        if not subject.lower().startswith("re:"):
            subject = f"Re: {subject}"

        result = await self.gmail_service.send_reply(
            user=user,
            to_email=source_email.sender,
            subject=subject,
            body=draft.content,
            thread_id=source_email.thread_id,
            in_reply_to=source_email.message_id_header or "",
            references=source_email.references_header or source_email.message_id_header or "",
        )
        logger.info("Dispatch completed draft_id=%s user_id=%s", draft.id, user.id)
        return result
