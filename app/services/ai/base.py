from typing import Protocol

from app.models.draft import ToneEnum


class AbstractAIProvider(Protocol):
    async def generate_reply(
        self,
        inbound_subject: str,
        inbound_body: str,
        tone: ToneEnum,
        style_samples: list[str],
        signature: str | None = None,
        availability_slots: list[str] | None = None,
        custom_feedback: str | None = None,
        current_draft_content: str | None = None,
    ) -> str: ...
