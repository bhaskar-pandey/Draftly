import logging
from email.utils import parseaddr
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi import Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db
from app.models.draft import DraftStatus, ToneEnum
from app.models.user import User
from app.repositories.email_repository import EmailRepository
from app.schemas.draft import (
    DraftDetailOut,
    DraftOut,
    DraftRegenerateRequest,
    DraftTransitionResponse,
    DraftUpdateRequest,
)
from app.services.draft_service import DraftService
from app.tasks.dispatch_tasks import dispatch_email_task

router = APIRouter()
logger = logging.getLogger(__name__)


def _to_draft_out(draft) -> DraftOut:
    return DraftOut(
        id=draft.id,
        email_id=draft.email_id,
        content=draft.content,
        tone=draft.tone,
        status=draft.status,
        failure_reason=draft.failure_reason,
        created_at=draft.created_at,
        updated_at=draft.updated_at,
    )


def _derive_user_name(current_user: User) -> str | None:
    preferences = current_user.preferences if isinstance(current_user.preferences, dict) else {}
    for key in ("name", "full_name", "display_name"):
        value = preferences.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if current_user.email and "@" in current_user.email:
        local_part = current_user.email.split("@", 1)[0].replace(".", " ").strip()
        return local_part.title() if local_part else None
    return None


async def _to_draft_detail_out(draft, current_user: User, db: AsyncSession) -> DraftDetailOut:
    email_repo = EmailRepository(db)
    email = await email_repo.get_by_id(draft.email_id)
    if email is None:
        raise HTTPException(status_code=404, detail="Source email not found")

    sender_name, sender_email = parseaddr(email.sender)
    cleaned_sender_name = sender_name.strip() if sender_name and sender_name.strip() else None
    cleaned_sender_email = sender_email.strip().lower() if sender_email and sender_email.strip() else None

    return DraftDetailOut(
        **_to_draft_out(draft).model_dump(),
        user_email=current_user.email,
        user_name=_derive_user_name(current_user),
        sender_raw=email.sender,
        sender_email=cleaned_sender_email,
        sender_name=cleaned_sender_name,
        email_subject=email.subject,
        email_received_at=email.received_at,
        email_body=email.body,
    )


@router.get("", response_model=list[DraftOut])
async def list_drafts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    status: list[DraftStatus] = Query(default=[]),
    tone: ToneEnum | None = Query(default=None),
    search: str | None = Query(default=None, min_length=1),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    sort_by: str = Query(default="updated_at", pattern="^(created_at|updated_at)$"),
    sort_order: str = Query(default="desc", pattern="^(asc|desc)$"),
) -> list[DraftOut]:
    logger.info(
        "List drafts requested user_id=%s status_count=%s tone=%s search_present=%s limit=%s offset=%s sort_by=%s sort_order=%s",
        current_user.id,
        len(status),
        tone.value if tone else None,
        search is not None,
        limit,
        offset,
        sort_by,
        sort_order,
    )
    service = DraftService(db)
    drafts = await service.get_user_drafts(
        current_user.id,
        limit=limit,
        offset=offset,
        status=status or None,
        tone=tone,
        search=search,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    logger.info("List drafts completed user_id=%s draft_count=%s", current_user.id, len(drafts))
    return [_to_draft_out(d) for d in drafts]


@router.get("/{draft_id}", response_model=DraftDetailOut)
async def get_draft(
    draft_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DraftDetailOut:
    logger.info("Get draft requested user_id=%s draft_id=%s", current_user.id, draft_id)
    service = DraftService(db)
    draft = await service.get_user_draft(current_user.id, draft_id)
    logger.info("Get draft completed user_id=%s draft_id=%s status=%s", current_user.id, draft_id, draft.status.value)
    return await _to_draft_detail_out(draft, current_user, db)


@router.put("/{draft_id}", response_model=DraftOut)
async def update_draft(
    draft_id: UUID,
    request: DraftUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DraftOut:
    logger.info("Update draft requested user_id=%s draft_id=%s", current_user.id, draft_id)
    service = DraftService(db)
    draft = await service.update_content(current_user.id, draft_id, request.content)
    logger.info("Update draft completed user_id=%s draft_id=%s status=%s", current_user.id, draft_id, draft.status.value)
    return _to_draft_out(draft)


@router.post("/{draft_id}/approve", response_model=DraftTransitionResponse)
async def approve_draft(
    draft_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DraftTransitionResponse:
    logger.info("Approve draft requested user_id=%s draft_id=%s", current_user.id, draft_id)
    service = DraftService(db)
    draft = await service.get_user_draft(current_user.id, draft_id)
    draft = await service.transition(draft, DraftStatus.APPROVED)
    logger.info("Approve draft completed user_id=%s draft_id=%s", current_user.id, draft_id)
    return DraftTransitionResponse(id=draft.id, status=draft.status, message="Draft approved")


@router.post("/{draft_id}/reject", response_model=DraftTransitionResponse)
async def reject_draft(
    draft_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DraftTransitionResponse:
    logger.info("Reject draft requested user_id=%s draft_id=%s", current_user.id, draft_id)
    service = DraftService(db)
    draft = await service.get_user_draft(current_user.id, draft_id)
    draft = await service.transition(draft, DraftStatus.REJECTED)
    logger.info("Reject draft completed user_id=%s draft_id=%s", current_user.id, draft_id)
    return DraftTransitionResponse(id=draft.id, status=draft.status, message="Draft rejected")


@router.post("/{draft_id}/regenerate", response_model=DraftOut)
async def regenerate_draft(
    draft_id: UUID,
    request: DraftRegenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DraftOut:
    logger.info(
        "Regenerate draft requested user_id=%s draft_id=%s tone=%s custom_feedback_present=%s current_draft_present=%s",
        current_user.id,
        draft_id,
        request.tone.value if request.tone else None,
        bool(request.custom_feedback and request.custom_feedback.strip()),
        bool(request.current_draft_content and request.current_draft_content.strip()),
    )
    service = DraftService(db)
    draft = await service.regenerate(
        current_user.id,
        draft_id,
        tone=request.tone,
        user_preferences=current_user.preferences,
        availability_slots=[slot.model_dump(mode="json") for slot in request.availability_slots or []],
        custom_feedback=request.custom_feedback,
        current_draft_content=request.current_draft_content,
    )
    logger.info("Regenerate draft completed user_id=%s draft_id=%s", current_user.id, draft_id)
    return _to_draft_out(draft)


@router.post("/{draft_id}/send", response_model=DraftTransitionResponse)
async def send_draft(
    draft_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> DraftTransitionResponse:
    service = DraftService(db)
    draft = await service.get_user_draft(current_user.id, draft_id)
    if draft.status != DraftStatus.APPROVED:
        raise HTTPException(status_code=400, detail="Draft must be approved before sending")

    task_result = dispatch_email_task.delay(str(current_user.id), str(draft.id))
    return DraftTransitionResponse(
        id=draft.id,
        status=draft.status,
        message=f"Dispatch queued with task_id={task_result.id}",
    )
