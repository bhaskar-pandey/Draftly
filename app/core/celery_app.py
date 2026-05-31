from celery import Celery

from app.config import get_settings

settings = get_settings()

celery_app = Celery(
    "draftly",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.tasks.email_tasks", "app.tasks.dispatch_tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    broker_connection_retry_on_startup=True,
)

celery_app.autodiscover_tasks(["app"])

import app.tasks.dispatch_tasks  # noqa: E402,F401
import app.tasks.email_tasks  # noqa: E402,F401
