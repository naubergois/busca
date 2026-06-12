from __future__ import annotations

import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from agenda_governador.models import SocialCrawlRun, SocialMention
from agenda_governador.social.config import SocialConfig
from agenda_governador.social.providers import PLATFORM_PROVIDERS, fetch_ddg_site
from agenda_governador.social.queries import build_platform_queries, build_search_queries
from agenda_governador.social.utils import mention_id, mentions_subject, within_lookback

logger = logging.getLogger(__name__)
TIMEZONE = ZoneInfo("America/Fortaleza")


class SocialCollector:
    def __init__(self, config: SocialConfig | None = None) -> None:
        self.config = config or SocialConfig.from_env()

    def collect(self) -> tuple[list[SocialMention], SocialCrawlRun]:
        started_at = datetime.now(TIMEZONE)
        if not self.config.enabled:
            finished_at = datetime.now(TIMEZONE)
            return [], SocialCrawlRun(
                started_at=started_at,
                finished_at=finished_at,
                platforms_requested=0,
                mentions_found=0,
                status="skipped",
                message="SOCIAL_CRAWL_ENABLED=false",
            )

        raw_items: list[dict] = []
        platforms = [p for p in self.config.platforms if p in PLATFORM_PROVIDERS or p == "social"]
        if "social" not in platforms:
            platforms.append("social")

        for platform in platforms:
            providers = PLATFORM_PROVIDERS.get(platform, [])
            queries = build_platform_queries(self.config, platform) if platform != "social" else build_search_queries(self.config)
            for query in queries:
                for provider_name, fetch_fn in providers:
                    try:
                        batch = fetch_fn(self.config, query, self.config.max_results_per_query)
                        raw_items.extend(batch)
                        logger.info(
                            "Social %s/%s query=%r → %d itens",
                            platform,
                            provider_name,
                            query,
                            len(batch),
                        )
                    except Exception as exc:
                        logger.warning("Provider %s falhou (%s): %s", provider_name, query, exc)

        if self.config.governor_instagram_handle:
            handle = self.config.governor_instagram_handle
            profile_query = f"@{handle} site:instagram.com"
            raw_items.extend(
                fetch_ddg_site(
                    self.config,
                    profile_query,
                    "instagram.com",
                    self.config.max_results_per_query,
                    "instagram",
                    "instagram_profile_ddg",
                )
            )

        mentions = self._normalize_and_filter(raw_items)
        finished_at = datetime.now(TIMEZONE)
        status = "success" if mentions else "success"
        run = SocialCrawlRun(
            started_at=started_at,
            finished_at=finished_at,
            platforms_requested=len(platforms),
            mentions_found=len(mentions),
            status=status,
            message=None if mentions else "Nenhuma menção encontrada nas fontes consultadas",
        )
        return mentions, run

    def _normalize_and_filter(self, items: list[dict]) -> list[SocialMention]:
        seen_urls: set[str] = set()
        mentions: list[SocialMention] = []

        for item in items:
            url = (item.get("url") or "").strip()
            title = (item.get("title") or "").strip()
            if not url or not title or url in seen_urls:
                continue

            combined = f"{title} {item.get('summary', '')}"
            if not mentions_subject(combined, self.config.governor_name, self.config.governor_aliases):
                continue

            published_at = item.get("published_at")
            if not within_lookback(published_at, self.config.days_lookback):
                continue

            seen_urls.add(url)
            mentions.append(
                SocialMention(
                    url=url,
                    title=title,
                    summary=item.get("summary"),
                    platform=item.get("platform") or "social",
                    provider=item.get("provider") or "unknown",
                    query_used=item.get("query"),
                    handle=item.get("handle"),
                    published_at=published_at,
                )
            )

        mentions.sort(
            key=lambda m: m.published_at or datetime.min,
            reverse=True,
        )
        return mentions


def run_social_crawl(config: SocialConfig | None = None) -> tuple[list[SocialMention], SocialCrawlRun]:
    collector = SocialCollector(config=config)
    return collector.collect()
