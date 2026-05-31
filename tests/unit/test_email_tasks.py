import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

from app.models.email import Email
from app.models.user import User
from app.tasks import email_tasks


def _email(user_id: uuid.UUID, sender: str) -> Email:
    return Email(
        user_id=user_id,
        gmail_message_id=str(uuid.uuid4()),
        thread_id=str(uuid.uuid4()),
        sender=sender,
        subject="Subject",
        body="Body",
        message_id_header=None,
        references_header=None,
        received_at=datetime.now(UTC),
    )


def _user_with_domains(domains: list[str] | None) -> User:
    return User(
        id=uuid.uuid4(),
        email="sync-user@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
        token_expiry_epoch=9999999999,
        preferences={"allowed_sender_domains": domains or []},
        is_active=True,
    )


def test_sync_emails_task_filters_queue_by_allowed_domains(monkeypatch) -> None:
    user = _user_with_domains(["example.com", "partner.org"])
    emails = [
        _email(user.id, "Alice <alice@example.com>"),
        _email(user.id, "bob@other.com"),
        _email(user.id, "Carol <carol@partner.org>"),
    ]

    async def fake_get_by_id(_):
        return user

    async def fake_fetch_recent_unread_emails(*_, **kwargs):
        assert kwargs["max_results"] == 10
        return emails

    queued: list[tuple[str, str]] = []

    def fake_delay(user_id: str, email_id: str):
        queued.append((user_id, email_id))

    class FakeAsyncSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return None

    monkeypatch.setattr(email_tasks, "AsyncSessionLocal", lambda: FakeAsyncSession())
    monkeypatch.setattr(email_tasks.UserRepository, "get_by_id", AsyncMock(side_effect=fake_get_by_id))
    monkeypatch.setattr(email_tasks.GmailService, "fetch_recent_unread_emails", AsyncMock(side_effect=fake_fetch_recent_unread_emails))
    monkeypatch.setattr(email_tasks.generate_draft_task, "delay", fake_delay)

    result = email_tasks.sync_emails_task.run(str(user.id))

    assert result["created"] == 3
    assert len(queued) == 2


def test_sync_emails_task_with_empty_domain_filter_queues_all(monkeypatch) -> None:
    user = _user_with_domains([])
    emails = [
        _email(user.id, "one@a.com"),
        _email(user.id, "two@b.com"),
    ]

    async def fake_get_by_id(_):
        return user

    async def fake_fetch_recent_unread_emails(*_, **kwargs):
        assert kwargs["max_results"] == 10
        return emails

    queued: list[tuple[str, str]] = []

    def fake_delay(user_id: str, email_id: str):
        queued.append((user_id, email_id))

    class FakeAsyncSession:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, exc_type, exc, tb):
            return None

    monkeypatch.setattr(email_tasks, "AsyncSessionLocal", lambda: FakeAsyncSession())
    monkeypatch.setattr(email_tasks.UserRepository, "get_by_id", AsyncMock(side_effect=fake_get_by_id))
    monkeypatch.setattr(email_tasks.GmailService, "fetch_recent_unread_emails", AsyncMock(side_effect=fake_fetch_recent_unread_emails))
    monkeypatch.setattr(email_tasks.generate_draft_task, "delay", fake_delay)

    result = email_tasks.sync_emails_task.run(str(user.id))

    assert result["created"] == 2
    assert len(queued) == 2
