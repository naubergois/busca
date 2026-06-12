from __future__ import annotations

import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from agenda_governador.config import AGENDA_KEYWORDS
from agenda_governador.models import AgendaEvent

TIMEZONE = ZoneInfo("America/Fortaleza")


def is_agenda_related(text: str, *, strict: bool = False) -> bool:
    normalized = text.lower()
    if not strict:
        return True
    return any(keyword in normalized for keyword in AGENDA_KEYWORDS)


def parse_twitter_date(raw: str) -> datetime:
    return datetime.strptime(raw, "%a %b %d %H:%M:%S %z %Y")


def parse_rfc3339(raw: str) -> datetime:
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    return datetime.fromisoformat(raw)


def event_from_mention(
    *,
    source: str,
    title: str,
    url: str | None,
    published_at: datetime | None,
    description: str | None = None,
    location: str | None = None,
    event_date: date | None = None,
    strict_keywords: bool = True,
) -> AgendaEvent | None:
    text_blob = " ".join(filter(None, [title, description, url]))
    if strict_keywords and not is_agenda_related(text_blob, strict=True):
        return None

    resolved_date = event_date
    if resolved_date is None and published_at is not None:
        resolved_date = published_at.astimezone(TIMEZONE).date()
    if resolved_date is None:
        resolved_date = datetime.now(TIMEZONE).date()

    weekday = None
    if published_at is not None:
        weekday = published_at.astimezone(TIMEZONE).strftime("%a").upper()

    time_label = None
    if published_at is not None:
        time_label = published_at.astimezone(TIMEZONE).strftime("%H:%M")

    clean_title = re.sub(r"\s+", " ", title).strip()
    if not clean_title:
        return None

    return AgendaEvent(
        event_date=resolved_date,
        weekday=weekday,
        time=time_label,
        title=clean_title[:500],
        location=location,
        url=url,
        source=source,
        description=(description or "")[:2000] or None,
        published_at=published_at,
    )
