import asyncio
import logging
from collections.abc import Coroutine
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


# Use a worker-local event loop and reuse it for tasks on this process. This mirrors the
# approach used in `app/tasks/email_tasks.py` and avoids creating new event loops with
# `asyncio.run()` which can clash with connection usage in asyncpg/SQLAlchemy when
# Celery runs multiple tasks concurrently in the same process.
_worker_event_loop: asyncio.AbstractEventLoop | None = None


def _run_on_worker_loop(coro: Coroutine[object, object, dict]) -> dict:
    global _worker_event_loop
    if _worker_event_loop is None or _worker_event_loop.is_closed():
        _worker_event_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_event_loop)
    return _worker_event_loop.run_until_complete(coro)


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

    # Run the coroutine on the worker-local loop instead of using asyncio.run()
    return _run_on_worker_loop(_run())
