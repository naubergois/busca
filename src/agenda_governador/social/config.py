from __future__ import annotations

import os
from dataclasses import dataclass


def _csv(value: str | None, default: str) -> tuple[str, ...]:
    raw = (value if value is not None else default).strip()
    return tuple(part.strip() for part in raw.split(",") if part.strip())


@dataclass(frozen=True)
class SocialConfig:
    enabled: bool
    governor_name: str
    governor_aliases: tuple[str, ...]
    governor_instagram_handle: str | None
    platforms: tuple[str, ...]
    max_results_per_query: int
    days_lookback: int
    nitter_instances: tuple[str, ...]
    mastodon_instances: tuple[str, ...]
    lemmy_instances: tuple[str, ...]
    invidious_instances: tuple[str, ...]
    user_agent: str

    @classmethod
    def from_env(cls) -> SocialConfig:
        return cls(
            enabled=os.getenv("SOCIAL_CRAWL_ENABLED", "true").lower() in {"1", "true", "yes"},
            governor_name=os.getenv("GOVERNOR_NAME", "Elmano de Freitas"),
            governor_aliases=_csv(
                os.getenv("GOVERNOR_ALIASES"),
                "elmano,elmano de freitas,governador elmano",
            ),
            governor_instagram_handle=(
                os.getenv("GOVERNOR_INSTAGRAM_HANDLE", "elmanodefreitas").strip().lstrip("@") or None
            ),
            platforms=_csv(
                os.getenv("SOCIAL_PLATFORMS"),
                "twitter,instagram,reddit,youtube,bluesky,mastodon,telegram,threads,tiktok",
            ),
            max_results_per_query=max(3, int(os.getenv("SOCIAL_MAX_RESULTS_PER_QUERY", "12"))),
            days_lookback=max(1, int(os.getenv("SOCIAL_DAYS_LOOKBACK", "7"))),
            nitter_instances=_csv(
                os.getenv("NITTER_INSTANCES"),
                "nitter.poast.org,nitter.privacydev.net",
            ),
            mastodon_instances=_csv(
                os.getenv("MASTODON_INSTANCES"),
                "mastodon.social,mastodon.online",
            ),
            lemmy_instances=_csv(
                os.getenv("LEMMY_INSTANCES"),
                "lemmy.world,lemmy.ml",
            ),
            invidious_instances=_csv(
                os.getenv("INVIDIOUS_INSTANCES"),
                "yewtu.be,inv.nadeko.net",
            ),
            user_agent=os.getenv(
                "SOCIAL_USER_AGENT",
                "AgendaGovernadorBot/0.2 (+monitoramento interno; Ceará)",
            ),
        )
