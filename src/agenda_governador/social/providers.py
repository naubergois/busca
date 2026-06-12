from __future__ import annotations

import logging
import urllib.parse
from datetime import datetime
from typing import Callable

import feedparser
import httpx

from agenda_governador.social.config import SocialConfig
from agenda_governador.social.utils import detect_platform, headers, parse_social_date, strip_html

logger = logging.getLogger(__name__)

SocialItem = dict


def _item(
    *,
    url: str,
    title: str,
    summary: str,
    published_at: datetime | None,
    platform: str,
    provider: str,
    query: str,
    handle: str | None = None,
) -> SocialItem:
    return {
        "url": url[:700],
        "title": title[:500],
        "summary": summary[:5000],
        "published_at": published_at,
        "platform": platform,
        "provider": provider,
        "query": query,
        "handle": handle,
    }


def _build_ddgs_client():
    try:
        from ddgs import DDGS as DDGSClient
    except ImportError:
        try:
            from duckduckgo_search import DDGS as DDGSClient
        except ImportError:
            return None
    return DDGSClient


def fetch_reddit_public(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    params = {"q": query, "sort": "new", "limit": min(limit, 25), "type": "link"}
    url = f"https://www.reddit.com/search.json?{urllib.parse.urlencode(params)}"
    try:
        with httpx.Client(timeout=25.0, headers=headers(config.user_agent), follow_redirects=True) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.debug("Reddit falhou para %r: %s", query, exc)
        return []

    items: list[SocialItem] = []
    for child in data.get("data", {}).get("children", [])[:limit]:
        post = child.get("data") or {}
        link = post.get("url") or post.get("permalink")
        if not link:
            continue
        if link.startswith("/"):
            link = f"https://www.reddit.com{link}"
        title = post.get("title") or "Post Reddit"
        text = post.get("selftext") or ""
        subreddit = post.get("subreddit") or "?"
        author = post.get("author") or "?"
        score = post.get("score") or 0
        comments = post.get("num_comments") or 0
        summary = (
            f"r/{subreddit} · u/{author}: {title}\n{text[:500]}\n\n"
            f"Engajamento — upvotes: {score}, comentários: {comments}"
        )
        items.append(
            _item(
                url=link,
                title=title,
                summary=summary,
                published_at=parse_social_date(post.get("created_utc")),
                platform="reddit",
                provider="reddit_public",
                query=query,
                handle=f"u/{author}",
            )
        )
    return items


def fetch_nitter_rss(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    items: list[SocialItem] = []
    encoded = urllib.parse.quote(query)
    for instance in config.nitter_instances:
        if items:
            break
        rss_url = f"https://{instance}/search/rss?f=tweets&q={encoded}"
        try:
            with httpx.Client(timeout=20.0, headers=headers(config.user_agent), follow_redirects=True) as client:
                resp = client.get(rss_url)
                resp.raise_for_status()
                feed = feedparser.parse(resp.text)
        except Exception as exc:
            logger.debug("Nitter %s falhou: %s", instance, exc)
            continue

        for entry in feed.entries[:limit]:
            link = getattr(entry, "link", None)
            if not link:
                continue
            title = getattr(entry, "title", "") or "Post X/Twitter"
            summary = f"{title}\n{strip_html(getattr(entry, 'summary', '') or '')[:500]}"
            items.append(
                _item(
                    url=link,
                    title=title[:500],
                    summary=summary,
                    published_at=parse_social_date(getattr(entry, "published", None)),
                    platform="twitter",
                    provider="nitter_rss",
                    query=query,
                )
            )
    return items


def fetch_ddg_site(config: SocialConfig, query: str, site: str, limit: int, platform: str, provider: str) -> list[SocialItem]:
    ddgs_cls = _build_ddgs_client()
    if ddgs_cls is None:
        return []

    search_q = f"{query} site:{site}"
    items: list[SocialItem] = []
    try:
        with ddgs_cls() as ddgs:
            results = list(ddgs.text(search_q, region="br-pt", max_results=limit))
    except Exception as exc:
        logger.debug("DDG site:%s falhou: %s", site, exc)
        return []

    for row in results:
        link = row.get("href") or row.get("url")
        if not link:
            continue
        title = row.get("title") or f"Menção {platform}"
        body = row.get("body") or ""
        items.append(
            _item(
                url=link,
                title=title[:500],
                summary=f"{title}\n{body[:500]}",
                published_at=None,
                platform=platform,
                provider=provider,
                query=query,
            )
        )
    return items


def fetch_duckduckgo_social(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    ddgs_cls = _build_ddgs_client()
    if ddgs_cls is None:
        return []

    searches = [
        f"{query} site:twitter.com OR site:x.com",
        f"{query} site:instagram.com",
        f"{query} site:youtube.com OR site:youtu.be",
        f"{query} site:facebook.com",
        f"{query} site:tiktok.com",
        f"{query} site:threads.net",
    ]
    items: list[SocialItem] = []
    seen: set[str] = set()
    per_query = max(3, limit // len(searches))

    try:
        with ddgs_cls() as ddgs:
            for search_q in searches:
                if len(items) >= limit:
                    break
                try:
                    results = list(ddgs.text(search_q, region="br-pt", max_results=per_query))
                except Exception:
                    continue
                for row in results:
                    link = row.get("href") or row.get("url")
                    if not link or link in seen:
                        continue
                    seen.add(link)
                    title = row.get("title") or "Menção social"
                    body = row.get("body") or ""
                    platform = detect_platform(link)
                    items.append(
                        _item(
                            url=link,
                            title=title[:500],
                            summary=f"{title}\n{body[:500]}",
                            published_at=None,
                            platform=platform,
                            provider="duckduckgo_social",
                            query=query,
                        )
                    )
                    if len(items) >= limit:
                        break
    except Exception as exc:
        logger.debug("DuckDuckGo social falhou: %s", exc)
    return items


def fetch_bluesky(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    params = {"q": query, "limit": min(limit, 25)}
    endpoint = "https://public.api.bsky.app/xrpc/app.bsky.feed.searchPosts"
    try:
        with httpx.Client(timeout=25.0, headers=headers(config.user_agent)) as client:
            resp = client.get(endpoint, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.debug("Bluesky falhou: %s", exc)
        return fetch_ddg_site(config, query, "bsky.app", limit, "bluesky", "bluesky_ddg")

    items: list[SocialItem] = []
    for post in data.get("posts", [])[:limit]:
        record = post.get("record") or {}
        text = record.get("text") or ""
        handle = (post.get("author") or {}).get("handle") or "?"
        uri = post.get("uri") or ""
        post_id = uri.split("/")[-1] if uri else ""
        link = (
            f"https://bsky.app/profile/{handle}/post/{post_id}"
            if post_id
            else f"https://bsky.app/profile/{handle}"
        )
        likes = post.get("likeCount") or 0
        reposts = post.get("repostCount") or 0
        replies = post.get("replyCount") or 0
        summary = (
            f"@{handle}: {text.strip()}\n\n"
            f"Engajamento — likes: {likes}, reposts: {reposts}, respostas: {replies}"
        )
        items.append(
            _item(
                url=link,
                title=text.strip()[:500] or f"Bluesky de @{handle}",
                summary=summary,
                published_at=parse_social_date(record.get("createdAt")),
                platform="bluesky",
                provider="bluesky",
                query=query,
                handle=f"@{handle}",
            )
        )
    return items


def fetch_mastodon(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    items: list[SocialItem] = []
    seen_urls: set[str] = set()
    for instance in config.mastodon_instances:
        if len(items) >= limit:
            break
        params = {"q": query, "type": "statuses", "limit": min(limit, 20), "resolve": "true"}
        url = f"https://{instance}/api/v2/search?{urllib.parse.urlencode(params)}"
        try:
            with httpx.Client(timeout=20.0, headers=headers(config.user_agent)) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.debug("Mastodon %s falhou: %s", instance, exc)
            continue

        for status in data.get("statuses", []):
            if len(items) >= limit:
                break
            link = status.get("url")
            if not link or link in seen_urls:
                continue
            seen_urls.add(link)
            content = strip_html(status.get("content") or "")
            acct = (status.get("account") or {}).get("acct") or "?"
            favourites = status.get("favourites_count") or 0
            reblogs = status.get("reblogs_count") or 0
            replies = status.get("replies_count") or 0
            summary = (
                f"@{acct} ({instance}): {content[:500]}\n\n"
                f"Engajamento — likes: {favourites}, boosts: {reblogs}, respostas: {replies}"
            )
            items.append(
                _item(
                    url=link,
                    title=content[:500] or f"Post Mastodon de @{acct}",
                    summary=summary,
                    published_at=parse_social_date(status.get("created_at")),
                    platform="mastodon",
                    provider="mastodon",
                    query=query,
                    handle=f"@{acct}",
                )
            )
    return items


def fetch_youtube_invidious(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    items: list[SocialItem] = []
    for instance in config.invidious_instances:
        if items:
            break
        params = {"q": query, "type": "video", "sort_by": "upload_date"}
        url = f"https://{instance}/api/v1/search?{urllib.parse.urlencode(params)}"
        try:
            with httpx.Client(timeout=25.0, headers=headers(config.user_agent)) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.debug("Invidious %s falhou: %s", instance, exc)
            continue

        for video in data[:limit]:
            vid = video.get("videoId")
            if not vid:
                continue
            link = f"https://www.youtube.com/watch?v={vid}"
            title = video.get("title") or "Vídeo YouTube"
            author = video.get("author") or "?"
            views = video.get("viewCount") or 0
            summary = f"{author}: {title}\n\nEngajamento — views: {views}"
            items.append(
                _item(
                    url=link,
                    title=title,
                    summary=summary,
                    published_at=parse_social_date(video.get("published")),
                    platform="youtube",
                    provider="youtube_invidious",
                    query=query,
                    handle=author,
                )
            )
    return items


def fetch_lemmy(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    items: list[SocialItem] = []
    for instance in config.lemmy_instances:
        if items:
            break
        params = {"q": query, "type_": "Posts", "limit": min(limit, 20), "sort": "New"}
        url = f"https://{instance}/api/v3/search?{urllib.parse.urlencode(params)}"
        try:
            with httpx.Client(timeout=20.0, headers=headers(config.user_agent)) as client:
                resp = client.get(url)
                resp.raise_for_status()
                data = resp.json()
        except Exception as exc:
            logger.debug("Lemmy %s falhou: %s", instance, exc)
            continue

        for post in data.get("posts", [])[:limit]:
            p = post.get("post") or {}
            link = p.get("url") or p.get("ap_id")
            if not link:
                continue
            title = p.get("name") or "Post Lemmy"
            body = p.get("body") or ""
            community = (post.get("community") or {}).get("name") or "?"
            score = post.get("counts", {}).get("score") or 0
            comments = post.get("counts", {}).get("comments") or 0
            summary = (
                f"!{community} · {title}\n{body[:500]}\n\n"
                f"Engajamento — score: {score}, comentários: {comments}"
            )
            items.append(
                _item(
                    url=link,
                    title=title,
                    summary=summary,
                    published_at=parse_social_date(p.get("published")),
                    platform="lemmy",
                    provider="lemmy",
                    query=query,
                )
            )
    return items


def fetch_telegram_ica(config: SocialConfig, query: str, limit: int) -> list[SocialItem]:
    params = {"q": query, "limit": min(limit, 20)}
    url = f"https://tg.i-c-a.org/api/v1/search/posts?{urllib.parse.urlencode(params)}"
    try:
        with httpx.Client(timeout=25.0, headers=headers(config.user_agent)) as client:
            resp = client.get(url)
            resp.raise_for_status()
            data = resp.json()
    except Exception as exc:
        logger.debug("Telegram ICA falhou: %s", exc)
        return []

    items: list[SocialItem] = []
    for post in data.get("items", data.get("results", []))[:limit]:
        link = post.get("link") or post.get("url")
        if not link and post.get("channel") and post.get("id"):
            link = f"https://t.me/{post['channel']}/{post['id']}"
        if not link:
            continue
        text = post.get("text") or post.get("message") or ""
        channel = post.get("channel") or post.get("peer") or "?"
        views = post.get("views") or 0
        summary = f"Telegram @{channel}: {text[:500]}\n\nViews: {views}"
        items.append(
            _item(
                url=link,
                title=text[:500] or f"Telegram @{channel}",
                summary=summary,
                published_at=parse_social_date(post.get("date") or post.get("timestamp")),
                platform="telegram",
                provider="telegram_ica",
                query=query,
                handle=f"@{channel}",
            )
        )
    return items


ProviderFn = Callable[[SocialConfig, str, int], list[SocialItem]]

PLATFORM_PROVIDERS: dict[str, list[tuple[str, ProviderFn]]] = {
    "twitter": [
        ("nitter_rss", fetch_nitter_rss),
        ("twitter_ddg", lambda cfg, q, l: fetch_ddg_site(cfg, q, "twitter.com", l, "twitter", "twitter_ddg")),
    ],
    "instagram": [
        ("instagram_ddg", lambda cfg, q, l: fetch_ddg_site(cfg, q, "instagram.com", l, "instagram", "instagram_ddg")),
    ],
    "reddit": [("reddit_public", fetch_reddit_public)],
    "youtube": [
        ("youtube_invidious", fetch_youtube_invidious),
        ("youtube_ddg", lambda cfg, q, l: fetch_ddg_site(cfg, q, "youtube.com", l, "youtube", "youtube_ddg")),
    ],
    "bluesky": [("bluesky", fetch_bluesky)],
    "mastodon": [("mastodon", fetch_mastodon)],
    "lemmy": [("lemmy", fetch_lemmy)],
    "telegram": [("telegram_ica", fetch_telegram_ica)],
    "threads": [
        ("threads_ddg", lambda cfg, q, l: fetch_ddg_site(cfg, q, "threads.net", l, "threads", "threads_ddg")),
    ],
    "tiktok": [
        ("tiktok_ddg", lambda cfg, q, l: fetch_ddg_site(cfg, q, "tiktok.com", l, "tiktok", "tiktok_ddg")),
    ],
    "social": [("duckduckgo_social", fetch_duckduckgo_social)],
}
