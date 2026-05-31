from __future__ import annotations

import logging

from celery.result import AsyncResult
from fastapi import APIRouter, Depends

from app.core.celery_app import celery_app
from app.dependencies import get_current_user
from app.models.user import User
from app.schemas.task import TaskStatusResponse

router = APIRouter(prefix="/tasks")
logger = logging.getLogger(__name__)


@router.get("/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str, current_user: User = Depends(get_current_user)) -> TaskStatusResponse:
    logger.info("Task status requested user_id=%s task_id=%s", current_user.id, task_id)
    task = AsyncResult(task_id, app=celery_app)
    result_text: str | None = None
    details_text: str | None = None

    if task.ready():
        raw_result = task.result
        result_text = None if raw_result is None else str(raw_result)
        if task.failed():
            details_text = result_text

    logger.info("Task status returned user_id=%s task_id=%s state=%s ready=%s", current_user.id, task_id, task.state, task.ready())

    return TaskStatusResponse(
        task_id=task_id,
        state=task.state,
        is_ready=task.ready(),
        is_successful=task.successful() if task.ready() else False,
        result=result_text,
        details=details_text,
    )
