import pytest

from app.models.draft import ToneEnum
from app.services.ai.openrouter import OpenRouterProvider


class _FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = type("Msg", (), {"content": content})


class _FakeCompletion:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeChoice(content)]


@pytest.mark.asyncio
async def test_openrouter_provider_mocked(mocker) -> None:
    provider = OpenRouterProvider()

    mocked = mocker.AsyncMock(return_value=_FakeCompletion("Generated reply"))
    provider.client.chat.completions.create = mocked

    result = await provider.generate_reply(
        inbound_subject="Subject",
        inbound_body="Body",
        tone=ToneEnum.CONCISE,
        style_samples=["example"],
    )

    assert result == "Generated reply"
