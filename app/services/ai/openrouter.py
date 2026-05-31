import logging

from openai import AsyncOpenAI

from app.config import get_settings
from app.models.draft import ToneEnum

settings = get_settings()

logger = logging.getLogger(__name__)

class OpenRouterProvider:
    def __init__(self) -> None:
        self.client = AsyncOpenAI(
            api_key=settings.openrouter_api_key,
            base_url=settings.openrouter_base_url,
        )
        self.model = settings.openrouter_model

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
    ) -> str:
        style_context = "\n---\n".join(style_samples[-5:]) if style_samples else "No style samples"
        availability_context = (
            "\n".join(f"- {slot}" for slot in availability_slots)
            if availability_slots
            else "None"
        )
        feedback_context = custom_feedback if custom_feedback else "None"
        current_draft_context = current_draft_content if current_draft_content else "None"
        system_prompt = (
            "You are an email assistant that writes clear, professional replies. "
            f"Match tone={tone.value}. Preserve thread context and avoid hallucinations."
        )
        user_prompt = (
            f"Inbound subject: {inbound_subject}\n"
            f"Inbound email body:\n{inbound_body}\n\n"
            f"Writing style samples:\n{style_context}\n\n"
            f"Signature preference: {signature or 'None'}\n"
            f"Current draft to rewrite contextually:\n{current_draft_context}\n\n"
            f"Available meeting slots to optionally offer:\n{availability_context}\n"
            f"Additional user feedback to apply during regeneration:\n{feedback_context}\n"
            "Rewrite the current draft contextually based on inbound email and feedback. Return the revised draft only."
        )
        logger.info(f"Generating reply with OpenRouter model={self.model} tone={tone.value}")
        logger.info(f"User prompt: {user_prompt}")
        logger.info(f"System prompt: {system_prompt}")
        completion = await self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.4,
        )
        logger.info(f"Generated reply content: {completion.choices[0].message.content or ''}")
        return completion.choices[0].message.content or ""
