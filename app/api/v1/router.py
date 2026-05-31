from fastapi import APIRouter

from app.api.v1.auth import router as auth_router
from app.api.v1.calendar import router as calendar_router
from app.api.v1.drafts import router as drafts_router
from app.api.v1.emails import router as emails_router
from app.api.v1.settings import router as settings_router
from app.api.v1.tasks import router as tasks_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth", tags=["auth"])
router.include_router(emails_router, prefix="/emails", tags=["emails"])
router.include_router(calendar_router, tags=["calendar"])
router.include_router(drafts_router, prefix="/drafts", tags=["drafts"])
router.include_router(settings_router, tags=["settings"])
router.include_router(tasks_router, tags=["tasks"])
