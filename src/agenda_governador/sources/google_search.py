from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from ddgs import DDGS

from agenda_governador.config import GOOGLE_SEARCH_QUERIES, GOVERNADOR_NAME
from agenda_governador.models import AgendaEvent
from agenda_governador.sources.utils import TIMEZONE, event_from_mention

logger = logging.getLogger(__name__)


class GoogleSearchCollector:
    source = "google"

    def __init__(self, max_results_per_query: int = 8) -> None:
        self.max_results_per_query = max_results_per_query

    def collect(self, start: date, end: date) -> list[AgendaEvent]:
        seen_urls: set[str] = set()
        events: list[AgendaEvent] = []

        with DDGS() as ddgs:
            for query in GOOGLE_SEARCH_QUERIES:
                try:
                    results = ddgs.text(
                        query,
                        region="br-pt",
                        max_results=self.max_results_per_query,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Busca Google falhou (%s): %s", query, exc)
                    continue

                for item in results:
                    url = item.get("href") or item.get("url")
                    title = item.get("title") or ""
                    body = item.get("body") or ""
                    if not url or url in seen_urls:
                        continue
                    seen_urls.add(url)

                    if GOVERNADOR_NAME.split()[0].lower() not in f"{title} {body}".lower():
                        if "governador" not in f"{title} {body}".lower():
                            continue

                    event = event_from_mention(
                        source=self.source,
                        title=title,
                        url=url,
                        published_at=datetime.now(TIMEZONE),
                        description=body,
                        strict_keywords=True,
                    )
                    if event and start <= event.event_date <= end:
                        events.append(event)

        logger.info("Google: %s menções relevantes", len(events))
        return events
