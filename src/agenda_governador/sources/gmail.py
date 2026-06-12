from __future__ import annotations

import email
import imaplib
import logging
import os
import re
from datetime import date, datetime, timedelta
from email.header import decode_header
from zoneinfo import ZoneInfo

from agenda_governador.config import GMAIL_IMAP_HOST, GMAIL_SEARCH_KEYWORDS
from agenda_governador.models import AgendaEvent
from agenda_governador.sources.utils import event_from_mention

logger = logging.getLogger(__name__)
TIMEZONE = ZoneInfo("America/Fortaleza")


class GmailCollector:
    """
    Busca e-mails públicos/inbox configurado via IMAP (senha de app Gmail).
    Requer GMAIL_USER e GMAIL_APP_PASSWORD no ambiente.
    """

    source = "gmail"

    def __init__(
        self,
        user: str | None = None,
        app_password: str | None = None,
        mailbox: str = "INBOX",
    ) -> None:
        self.user = user or os.getenv("GMAIL_USER")
        self.app_password = app_password or os.getenv("GMAIL_APP_PASSWORD")
        self.mailbox = mailbox

    @property
    def enabled(self) -> bool:
        return bool(self.user and self.app_password)

    def collect(self, start: date, end: date) -> list[AgendaEvent]:
        if not self.enabled:
            logger.info("Gmail: credenciais não configuradas (GMAIL_USER/GMAIL_APP_PASSWORD)")
            return []

        since = (datetime.now(TIMEZONE) - timedelta(days=7)).strftime("%d-%b-%Y")
        events: list[AgendaEvent] = []

        try:
            with imaplib.IMAP4_SSL(GMAIL_IMAP_HOST) as client:
                client.login(self.user, self.app_password)
                client.select(self.mailbox)

                status, data = client.search(None, f'(SINCE "{since}")')
                if status != "OK":
                    return []

                for num in reversed(data[0].split()[-30:]):
                    status, msg_data = client.fetch(num, "(RFC822)")
                    if status != "OK" or not msg_data or not msg_data[0]:
                        continue

                    message = email.message_from_bytes(msg_data[0][1])
                    subject = _decode_header_value(message.get("Subject"))
                    sender = _decode_header_value(message.get("From"))
                    body = _extract_body(message)
                    blob = f"{subject} {body} {sender}".lower()

                    if not any(keyword in blob for keyword in GMAIL_SEARCH_KEYWORDS):
                        continue

                    date_header = message.get("Date")
                    published_at = (
                        email.utils.parsedate_to_datetime(date_header)
                        if date_header
                        else datetime.now(TIMEZONE)
                    )
                    if published_at.tzinfo is None:
                        published_at = published_at.replace(tzinfo=TIMEZONE)

                    event = event_from_mention(
                        source=self.source,
                        title=f"[Gmail] {subject or '(sem assunto)'}",
                        url=None,
                        published_at=published_at,
                        description=f"De: {sender}\n\n{body[:800]}",
                        location="Gmail",
                        strict_keywords=False,
                    )
                    if event and start <= event.event_date <= end:
                        events.append(event)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Gmail IMAP falhou: %s", exc)

        logger.info("Gmail: %s e-mails relevantes", len(events))
        return events


def _decode_header_value(value: str | None) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    chunks: list[str] = []
    for content, encoding in parts:
        if isinstance(content, bytes):
            chunks.append(content.decode(encoding or "utf-8", errors="replace"))
        else:
            chunks.append(content)
    return " ".join(chunks)


def _extract_body(message: email.message.Message) -> str:
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    return payload.decode(charset, errors="replace")
        return ""
    payload = message.get_payload(decode=True)
    if not payload:
        return ""
    charset = message.get_content_charset() or "utf-8"
    text = payload.decode(charset, errors="replace")
    return re.sub(r"\s+", " ", text).strip()
