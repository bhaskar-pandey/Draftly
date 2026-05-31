from types import SimpleNamespace

import pytest

from app.dependencies import get_current_user
from app.models.user import User


@pytest.mark.asyncio
async def test_task_status_endpoint_returns_celery_state(client, monkeypatch) -> None:
    user = User(
        id="11111111-1111-1111-1111-111111111111",
        email="tester@example.com",
        encrypted_access_token="enc",
        encrypted_refresh_token="enc",
        token_expiry_epoch=9999999999,
        preferences={},
        is_active=True,
    )

    async def override_current_user():
        return user

    from app.main import app

    app.dependency_overrides[get_current_user] = override_current_user

    from app.api.v1 import tasks as tasks_module

    class FakeAsyncResult:
        def __init__(self, task_id: str, app=None):
            self.task_id = task_id
            self.state = "SUCCESS"

        def ready(self):
            return True

        def successful(self):
            return True

        @property
        def result(self):
            return {"created": 3}

    monkeypatch.setattr(tasks_module, "AsyncResult", FakeAsyncResult)

    response = await client.get("/api/v1/tasks/task-123")
    assert response.status_code == 200
    payload = response.json()
    assert payload["task_id"] == "task-123"
    assert payload["state"] == "SUCCESS"
    assert payload["is_ready"] is True
    assert payload["is_successful"] is True
    assert payload["result"] == "{'created': 3}"
