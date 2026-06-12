from __future__ import annotations

import logging
from datetime import date, datetime

from ddgs import DDGS

from agenda_governador.config import SOCIAL_PROFILES
from agenda_governador.models import AgendaEvent
from agenda_governador.sources.utils import TIMEZONE, event_from_mention

logger = logging.getLogger(__name__)


class SocialWebCollector:
    """Busca menções públicas em Instagram e Facebook via pesquisa web."""

    def __init__(self, max_results: int = 6) -> None:
        self.max_results = max_results

    def collect(self, start: date, end: date) -> list[AgendaEvent]:
        events: list[AgendaEvent] = []
        targets = [p for p in SOCIAL_PROFILES if p.platform in {"instagram", "facebook"}]

        with DDGS() as ddgs:
            for profile in targets:
                query = (
                    f"site:{profile.platform}.com/{profile.handle} "
                    f"Elmano agenda OR compromisso OR reunião OR live"
                )
                try:
                    results = ddgs.text(query, region="br-pt", max_results=self.max_results)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Busca %s falhou: %s", profile.platform, exc)
                    continue

                for item in results:
                    event = event_from_mention(
                        source=profile.platform,
                        title=f"[{profile.label}] {item.get('title', '')}",
                        url=item.get("href") or item.get("url"),
                        published_at=datetime.now(TIMEZONE),
                        description=item.get("body"),
                        location=profile.platform.capitalize(),
                        strict_keywords=True,
                    )
                    if event and start <= event.event_date <= end:
                        events.append(event)

        logger.info("Redes sociais (web): %s menções", len(events))
        return events
