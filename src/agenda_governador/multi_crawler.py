from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from agenda_governador.crawler import AgendaCrawler
from agenda_governador.models import AgendaEvent, CrawlRun
from agenda_governador.sources.gmail import GmailCollector
from agenda_governador.sources.google_search import GoogleSearchCollector
from agenda_governador.sources.social_web import SocialWebCollector
from agenda_governador.sources.twitter import TwitterCollector
from agenda_governador.sources.youtube import YouTubeCollector

logger = logging.getLogger(__name__)
TIMEZONE = ZoneInfo("America/Fortaleza")


class MultiSourceCrawler:
    def __init__(self, days: int = 7) -> None:
        self.days = days
        self.official = AgendaCrawler()
        self.collectors = [
            GoogleSearchCollector(),
            YouTubeCollector(),
            TwitterCollector(),
            SocialWebCollector(),
            GmailCollector(),
        ]

    def date_window(self) -> tuple[date, date]:
        today = datetime.now(TIMEZONE).date()
        start = today + timedelta(days=1)
        end = start + timedelta(days=self.days - 1)
        return start, end

    def crawl(self) -> tuple[list[AgendaEvent], CrawlRun]:
        started_at = datetime.now(TIMEZONE)
        start, end = self.date_window()
        events: list[AgendaEvent] = []
        errors: list[str] = []

        try:
            official_events = self.official.fetch_range(days=self.days)
            events.extend(official_events)
            logger.info("Oficial ce.gov.br: %s eventos", len(official_events))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"ce.gov.br: {exc}")
            logger.exception("Falha na agenda oficial")

        for collector in self.collectors:
            name = getattr(collector, "source", collector.__class__.__name__)
            try:
                found = collector.collect(start, end)
                events.extend(found)
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{name}: {exc}")
                logger.exception("Falha no coletor %s", name)

        deduped = _dedupe_events(events)
        status = "success" if not errors else ("partial" if deduped else "failed")
        message = "; ".join(errors) if errors else None

        finished_at = datetime.now(TIMEZONE)
        run = CrawlRun(
            started_at=started_at,
            finished_at=finished_at,
            days_requested=self.days,
            events_found=len(deduped),
            status=status,
            message=message,
        )
        return deduped, run


def _dedupe_events(events: list[AgendaEvent]) -> list[AgendaEvent]:
    seen: set[str] = set()
    unique: list[AgendaEvent] = []
    for event in events:
        key = event.fingerprint
        if key in seen:
            continue
        seen.add(key)
        unique.append(event)
    return unique
