from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime
from typing import Any


@dataclass(frozen=True)
class AgendaEvent:
    event_date: date
    weekday: str | None
    time: str | None
    title: str
    location: str | None
    url: str | None
    source: str = "ce.gov.br"
    description: str | None = None
    published_at: datetime | None = None

    @property
    def fingerprint(self) -> str:
        return "|".join(
            [
                self.source,
                self.event_date.isoformat(),
                self.time or "",
                self.title.strip().lower(),
                (self.location or "").strip().lower(),
                (self.url or "").strip().lower(),
            ]
        )

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        payload["event_date"] = self.event_date.isoformat()
        if self.published_at is not None:
            payload["published_at"] = self.published_at.isoformat()
        return payload


@dataclass(frozen=True)
class CrawlRun:
    started_at: datetime
    finished_at: datetime
    days_requested: int
    events_found: int
    status: str
    message: str | None = None


@dataclass(frozen=True)
class SocialMention:
    url: str
    title: str
    summary: str | None
    platform: str
    provider: str
    query_used: str | None = None
    handle: str | None = None
    published_at: datetime | None = None

    @property
    def fingerprint(self) -> str:
        return self.url.strip().lower()

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.published_at:
            payload["published_at"] = self.published_at.isoformat()
        else:
            payload["published_at"] = None
        return payload


@dataclass(frozen=True)
class SocialCrawlRun:
    started_at: datetime
    finished_at: datetime
    platforms_requested: int
    mentions_found: int
    status: str
    message: str | None = None
