import asyncio
import logging
from collections.abc import Coroutine
from uuid import UUID

from app.core.celery_app import celery_app
from app.core.database import AsyncSessionLocal
from app.models.draft import Draft, DraftStatus, ToneEnum
from app.models.user import User
from app.repositories import DraftRepository
from app.repositories.email_repository import EmailRepository
from app.repositories.user_repository import UserRepository
from app.services.ai.openrouter import OpenRouterProvider
from app.services.gmail_service import GmailPermissionError, GmailService


logger = logging.getLogger(__name__)

_worker_event_loop: asyncio.AbstractEventLoop | None = None


def _run_on_worker_loop(coro: Coroutine[object, object, dict]) -> dict:
    global _worker_event_loop
    if _worker_event_loop is None or _worker_event_loop.is_closed():
        _worker_event_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_worker_event_loop)
    return _worker_event_loop.run_until_complete(coro)


@celery_app.task(name="tasks.sync_emails", bind=True)
def sync_emails_task(self, user_id: str) -> dict:
    async def _run() -> dict:
        logger.info("Email sync task started user_id=%s", user_id)
        async with AsyncSessionLocal() as db:
            user_repo = UserRepository(db)
            user = await user_repo.get_by_id(UUID(user_id))
            if user is None:
                logger.info("Email sync task user not found user_id=%s", user_id)
                return {"created": 0}

            gmail_service = GmailService(db)
            try:
                emails = await gmail_service.fetch_recent_unread_emails(user, max_results=10)
            except GmailPermissionError as exc:
                logger.warning(
                    "Email sync permission failure user_id=%s reason=%s details=%s",
                    user_id,
                    exc.reason,
                    exc.details,
                )
                return {
                    "created": 0,
                    "status": "permission_denied",
                    "reason": exc.reason,
                    "details": exc.details,
                }
            logger.info("Email sync task fetched emails user_id=%s email_count=%s", user_id, len(emails))

            allowed_domains = GmailService.normalize_domain_list(
                user.preferences.get("allowed_sender_domains") if user.preferences else None
            )
            logger.info(
                "Email sync domain filter applied user_id=%s allowed_domain_count=%s",
                user_id,
                len(allowed_domains),
            )

            for email in emails:
                sender_domain = GmailService.extract_domain_from_sender(email.sender)
                if allowed_domains and sender_domain not in allowed_domains:
                    logger.info(
                        "Email skipped by domain filter user_id=%s email_id=%s sender_domain=%s",
                        user_id,
                        email.id,
                        sender_domain,
                    )
                    continue
                logger.info("Queueing draft generation user_id=%s email_id=%s", user_id, email.id)
                generate_draft_task.delay(str(user.id), str(email.id))

            logger.info("Email sync task completed user_id=%s created=%s", user_id, len(emails))
            return {"created": len(emails)}

    return _run_on_worker_loop(_run())


@celery_app.task(name="tasks.generate_draft", bind=True)
def generate_draft_task(self, user_id: str, email_id: str) -> dict:
    async def _run() -> dict:
        logger.info("Generate draft task started user_id=%s email_id=%s", user_id, email_id)
        async with AsyncSessionLocal() as db:
            user_repo = UserRepository(db)
            email_repo = EmailRepository(db)
            draft_repo = DraftRepository(db)
            user = await user_repo.get_by_id(UUID(user_id))
            email = await email_repo.get_by_id(UUID(email_id))
            if user is None or email is None:
                logger.info(
                    "Generate draft task missing data user_present=%s email_present=%s user_id=%s email_id=%s",
                    user is not None,
                    email is not None,
                    user_id,
                    email_id,
                )
                return {"status": "not_found"}

            ai_provider = OpenRouterProvider()
            style_samples = await draft_repo.list_recent_sent_samples(user.id, limit=5)
            signature = user.preferences.get("signature_default") if user.preferences else None
            content = await ai_provider.generate_reply(
                inbound_subject=email.subject,
                inbound_body=email.body,
                tone=ToneEnum.FRIENDLY,
                style_samples=style_samples,
                signature=signature,
            )
            logger.info(f"Generated draft for user: {user_id} email: {email_id} content: {content}")
            draft = Draft(
                user_id=user.id,
                email_id=email.id,
                content=content,
                tone=ToneEnum.FRIENDLY,
                status=DraftStatus.PENDING_REVIEW,
            )
            db.add(draft)
            await db.commit()
            await db.refresh(draft)
            logger.info("Generate draft task completed user_id=%s email_id=%s draft_id=%s", user_id, email_id, draft.id)
            return {"status": "created", "draft_id": str(draft.id)}

    return _run_on_worker_loop(_run())
