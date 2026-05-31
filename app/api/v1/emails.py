import logging

from fastapi import APIRouter, Depends

from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.email import SyncEmailsResponse
from app.tasks.email_tasks import sync_emails_task

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/sync", response_model=SyncEmailsResponse)
async def sync_emails(current_user: User = Depends(get_current_user)) -> SyncEmailsResponse:
    logger.info("Email sync requested user_id=%s email=%s", current_user.id, current_user.email)
    result = sync_emails_task.delay(str(current_user.id))
    logger.info("Email sync queued user_id=%s task_id=%s", current_user.id, result.id)
    return SyncEmailsResponse(task_id=result.id, message="Email sync queued")
