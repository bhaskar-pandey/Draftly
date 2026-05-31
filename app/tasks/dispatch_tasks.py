import asyncio
import logging
from uuid import UUID

from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.models.draft import DraftStatus
from app.repositories.draft_repository import DraftRepository
from app.repositories.email_repository import EmailRepository
from app.repositories.user_repository import UserRepository
from app.services.dispatch_service import DispatchService
from app.services.gmail_service import GmailService


logger = logging.getLogger(__name__)


@celery_app.task(
    name="tasks.dispatch_email",
    bind=True,
    autoretry_for=(Exception,),
    max_retries=3,
    retry_backoff=True,
    retry_backoff_max=600,
)
def dispatch_email_task(self, user_id: str, draft_id: str) -> dict:
    async def _run() -> dict:
        logger.info("Dispatch task started user_id=%s draft_id=%s", user_id, draft_id)
        async with AsyncSessionLocal() as db:
            user_repo = UserRepository(db)
            draft_repo = DraftRepository(db)
            email_repo = EmailRepository(db)
            user = await user_repo.get_by_id(UUID(user_id))
            draft = await draft_repo.get_by_id(UUID(draft_id))
            source_email = await email_repo.get_by_id(draft.email_id) if draft else None
            if user is None or draft is None or source_email is None:
                logger.info(
                    "Dispatch task missing data user_present=%s draft_present=%s source_email_present=%s user_id=%s draft_id=%s",
                    user is not None,
                    draft is not None,
                    source_email is not None,
                    user_id,
                    draft_id,
                )
                return {"status": "not_found"}

            gmail_service = GmailService(db)
            dispatcher = DispatchService(gmail_service)

            try:
                response = await dispatcher.dispatch_approved_draft(user, draft, source_email)
                draft.status = DraftStatus.SENT
                await db.commit()
                logger.info("Dispatch task completed draft_id=%s status=sent", draft_id)
                return {"status": "sent", "gmail": response}
            except Exception as exc:
                draft.status = DraftStatus.FAILED
                draft.failure_reason = str(exc)
                await db.commit()
                logger.info("Dispatch task failed draft_id=%s error=%s", draft_id, str(exc))
                raise

    return asyncio.run(_run())
