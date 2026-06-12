from __future__ import annotations

import json
import logging
import re
from datetime import date, datetime, timedelta

import httpx

from agenda_governador.config import SOCIAL_PROFILES
from agenda_governador.models import AgendaEvent
from agenda_governador.sources.utils import TIMEZONE, event_from_mention, parse_twitter_date

logger = logging.getLogger(__name__)


class TwitterCollector:
    source = "twitter"

    def __init__(self, timeout: float = 30.0, limit: int = 20) -> None:
        self.timeout = timeout
        self.limit = limit
        self.handles = [
            profile.handle
            for profile in SOCIAL_PROFILES
            if profile.platform == "twitter" and profile.handle
        ]

    def collect(self, start: date, end: date) -> list[AgendaEvent]:
        events: list[AgendaEvent] = []
        cutoff = datetime.now(TIMEZONE) - timedelta(days=7)

        for handle in self.handles:
            try:
                events.extend(self._fetch_handle(handle, start, end, cutoff))
            except Exception as exc:  # noqa: BLE001
                logger.warning("X/Twitter falhou (@%s): %s", handle, exc)

        logger.info("X/Twitter: %s posts relevantes", len(events))
        return events

    def _fetch_handle(
        self,
        handle: str,
        start: date,
        end: date,
        cutoff: datetime,
    ) -> list[AgendaEvent]:
        url = (
            "https://syndication.twitter.com/srv/timeline-profile/"
            f"screen-name/{handle}?lang=pt&limit={self.limit}"
        )
        response = httpx.get(
            url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=self.timeout,
            follow_redirects=True,
        )
        response.raise_for_status()

        match = re.search(
            r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
            response.text,
            re.S,
        )
        if not match:
            return []

        payload = json.loads(match.group(1))
        entries = payload["props"]["pageProps"]["timeline"]["entries"]
        events: list[AgendaEvent] = []

        for entry in entries:
            if entry.get("type") != "tweet":
                continue

            tweet = entry["content"]["tweet"]
            text = tweet.get("full_text") or tweet.get("text") or ""
            created_raw = tweet.get("created_at")
            if not created_raw:
                continue

            published_at = parse_twitter_date(created_raw)
            if published_at < cutoff:
                continue

            tweet_id = tweet.get("id_str") or tweet.get("id")
            tweet_url = f"https://x.com/{handle}/status/{tweet_id}" if tweet_id else None

            event = event_from_mention(
                source=self.source,
                title=f"@{handle}: {text[:240]}",
                url=tweet_url,
                published_at=published_at,
                location="X (Twitter)",
                strict_keywords=True,
            )
            if event and start <= event.event_date <= end:
                events.append(event)

        return events
