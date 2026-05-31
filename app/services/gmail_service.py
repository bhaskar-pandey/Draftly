import base64
import binascii
from datetime import UTC, datetime
from email.message import EmailMessage
from email.utils import parseaddr
import logging
from typing import Any

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.email import Email
from app.models.user import User
from app.repositories.email_repository import EmailRepository
from app.services.auth_service import AuthService

logger = logging.getLogger(__name__)


class GmailPermissionError(Exception):
    def __init__(self, message: str, *, reason: str | None = None, details: str | None = None) -> None:
        super().__init__(message)
        self.reason = reason
        self.details = details

class GmailService:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.email_repo = EmailRepository(db)
        self.auth_service = AuthService(db)

    @staticmethod
    def _header_value(headers: list[dict[str, str]], name: str) -> str:
        for header in headers:
            if header.get("name", "").lower() == name.lower():
                return header.get("value", "")
        return ""

    @staticmethod
    def normalize_domain_list(domains: list[str] | None) -> set[str]:
        if not domains:
            return set()
        return {domain.strip().lower() for domain in domains if isinstance(domain, str) and domain.strip()}

    @staticmethod
    def extract_domain_from_sender(sender: str) -> str | None:
        if not sender:
            return None
        _, parsed = parseaddr(sender)
        email_addr = parsed or sender
        if "@" not in email_addr:
            return None
        domain = email_addr.rsplit("@", 1)[-1].strip().lower().strip(">\"'")
        return domain or None

    @staticmethod
    def _decode_gmail_data(data: str) -> str:
        if not data:
            return ""
        padding = "=" * (-len(data) % 4)
        try:
            decoded = base64.urlsafe_b64decode(f"{data}{padding}")
        except (binascii.Error, ValueError):
            return ""
        return decoded.decode("utf-8", errors="replace")

    def _extract_plaintext_body(self, payload: dict[str, Any] | None) -> str:
        if not payload:
            return ""

        mime_type = payload.get("mimeType", "")
        body_data = payload.get("body", {}).get("data", "")
        if mime_type == "text/plain" and body_data:
            return self._decode_gmail_data(body_data).strip()

        for part in payload.get("parts", []) or []:
            extracted = self._extract_plaintext_body(part)
            if extracted:
                return extracted

        if body_data:
            return self._decode_gmail_data(body_data).strip()
        return ""

    async def _auth_headers(self, user: User, force_refresh: bool = False) -> dict[str, str]:
        access_token = await self.auth_service.ensure_valid_access_token(user, force_refresh=force_refresh)
        logger.info(
            "Prepared Gmail auth headers user_id=%s force_refresh=%s token_suffix=%s",
            user.id,
            force_refresh,
            access_token[-8:] if len(access_token) >= 8 else "short",
        )
        return {"Authorization": f"Bearer {access_token}"}

    @staticmethod
    def _parse_google_error(response: httpx.Response) -> tuple[str | None, str | None]:
        try:
            payload = response.json().get("error", {})
            errors = payload.get("errors", [])
            reason = errors[0].get("reason") if errors else None
            message = payload.get("message")
            return reason, message
        except Exception:
            return None, response.text[:200]

    async def fetch_recent_unread_emails(self, user: User, max_results: int = 10) -> list[Email]:
        headers = await self._auth_headers(user)

        async with httpx.AsyncClient(timeout=30) as client:
            list_response = await client.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                params={"q": "is:unread", "maxResults": max_results},
                headers=headers,
            )
            if list_response.status_code == 401:
                headers = await self._auth_headers(user, force_refresh=True)
                list_response = await client.get(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages",
                    params={"q": "is:unread", "maxResults": max_results},
                    headers=headers,
                )
            if list_response.status_code == 403:
                reason, details = self._parse_google_error(list_response)
                raise GmailPermissionError(
                    "Gmail API access denied while listing unread messages",
                    reason=reason,
                    details=details,
                )
            list_response.raise_for_status()
            messages = list_response.json().get("messages", [])

            created: list[Email] = []
            for msg in messages:
                gmail_id = msg["id"]
                existing = await self.email_repo.get_by_gmail_message_id(user.id, gmail_id)
                if existing is not None:
                    continue

                msg_response = await client.get(
                    f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{gmail_id}",
                    params={"format": "full"},
                    headers=headers,
                )
                if msg_response.status_code == 401:
                    headers = await self._auth_headers(user, force_refresh=True)
                    msg_response = await client.get(
                        f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{gmail_id}",
                        params={"format": "full"},
                        headers=headers,
                    )
                if msg_response.status_code == 403:
                    reason, details = self._parse_google_error(msg_response)
                    raise GmailPermissionError(
                        "Gmail API access denied while fetching message details",
                        reason=reason,
                        details=details,
                    )
                msg_response.raise_for_status()
                details = msg_response.json()
                logger.info(f"Got message:\n {details}")
                payload_headers = details.get("payload", {}).get("headers", [])

                subject = self._header_value(payload_headers, "Subject")
                sender = self._header_value(payload_headers, "From")
                date_header = self._header_value(payload_headers, "Date")
                message_id_header = self._header_value(payload_headers, "Message-ID")
                references_header = self._header_value(payload_headers, "References")

                internal_epoch = int(details.get("internalDate", "0") or "0")
                received_at = (
                    datetime.fromtimestamp(internal_epoch / 1000, tz=UTC)
                    if internal_epoch > 0
                    else datetime.now(tz=UTC)
                )
                parsed_body = self._extract_plaintext_body(details.get("payload"))

                email_obj = Email(
                    user_id=user.id,
                    gmail_message_id=gmail_id,
                    thread_id=details.get("threadId", ""),
                    sender=sender,
                    subject=subject,
                    body=parsed_body or details.get("snippet", "") or f"Date: {date_header}",
                    message_id_header=message_id_header or None,
                    references_header=references_header or None,
                    received_at=received_at,
                )
                created.append(email_obj)

        for email in created:
            await self.email_repo.create(email)
        return created

    async def send_reply(
        self,
        user: User,
        to_email: str,
        subject: str,
        body: str,
        thread_id: str,
        in_reply_to: str,
        references: str,
    ) -> dict:
        headers = await self._auth_headers(user)

        message = EmailMessage()
        _, parsed_to = parseaddr(to_email)
        message["To"] = parsed_to or to_email
        message["Subject"] = subject
        if in_reply_to:
            message["In-Reply-To"] = in_reply_to
        if references:
            message["References"] = references
        message.set_content(body)

        raw_message = base64.urlsafe_b64encode(message.as_bytes()).decode()

        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                headers=headers,
                json={"raw": raw_message, "threadId": thread_id},
            )
            if response.status_code == 401:
                headers = await self._auth_headers(user, force_refresh=True)
                response = await client.post(
                    "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
                    headers=headers,
                    json={"raw": raw_message, "threadId": thread_id},
                )
            if response.status_code == 403:
                reason, details = self._parse_google_error(response)
                raise GmailPermissionError(
                    "Gmail API access denied while sending reply",
                    reason=reason,
                    details=details,
                )
            response.raise_for_status()
            return response.json()
