from __future__ import annotations

import logging
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime

import httpx

from agenda_governador.config import SOCIAL_PROFILES
from agenda_governador.models import AgendaEvent
from agenda_governador.sources.utils import TIMEZONE, event_from_mention

logger = logging.getLogger(__name__)
ATOM_NS = {"atom": "http://www.w3.org/2005/Atom", "media": "http://search.yahoo.com/mrss/"}


class YouTubeCollector:
    source = "youtube"

    def __init__(self, timeout: float = 30.0) -> None:
        self.timeout = timeout
        self.channels = [
            profile
            for profile in SOCIAL_PROFILES
            if profile.platform == "youtube" and profile.youtube_channel_id
        ]

    def collect(self, start: date, end: date) -> list[AgendaEvent]:
        events: list[AgendaEvent] = []
        cutoff = datetime.now(TIMEZONE) - timedelta(days=14)

        for profile in self.channels:
            feed_url = (
                f"https://www.youtube.com/feeds/videos.xml"
                f"?channel_id={profile.youtube_channel_id}"
            )
            try:
                response = httpx.get(
                    feed_url,
                    headers={"User-Agent": "AgendaGovernadorBot/0.1"},
                    timeout=self.timeout,
                    follow_redirects=True,
                )
                response.raise_for_status()
                events.extend(
                    self._parse_feed(
                        response.text,
                        channel_label=profile.label,
                        start=start,
                        end=end,
                        cutoff=cutoff,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("YouTube feed falhou (%s): %s", profile.label, exc)

        logger.info("YouTube: %s vídeos relevantes", len(events))
        return events

    def _parse_feed(
        self,
        xml_text: str,
        *,
        channel_label: str,
        start: date,
        end: date,
        cutoff: datetime,
    ) -> list[AgendaEvent]:
        root = ET.fromstring(xml_text)
        events: list[AgendaEvent] = []

        for entry in root.findall("atom:entry", ATOM_NS):
            title = (entry.findtext("atom:title", default="", namespaces=ATOM_NS) or "").strip()
            link_el = entry.find("atom:link[@rel='alternate']", ATOM_NS)
            url = link_el.get("href") if link_el is not None else None
            published_raw = entry.findtext("atom:published", default="", namespaces=ATOM_NS)
            description = entry.findtext("media:description", default="", namespaces=ATOM_NS)

            if not published_raw:
                continue

            published_at = parsedate_to_datetime(published_raw)
            if published_at.tzinfo is None:
                published_at = published_at.replace(tzinfo=TIMEZONE)
            if published_at < cutoff:
                continue

            event = event_from_mention(
                source=self.source,
                title=f"[{channel_label}] {title}",
                url=url,
                published_at=published_at,
                description=description,
                location="YouTube",
                strict_keywords=True,
            )
            if event and start <= event.event_date <= end:
                events.append(event)

        return events
