from __future__ import annotations

import hashlib
import re
from datetime import datetime, timedelta, timezone

HTTP_HEADERS = {
    "User-Agent": "AgendaGovernadorBot/0.2 (+monitoramento interno; Ceará)",
    "Accept": "application/json, text/html, application/rss+xml",
}


def headers(user_agent: str | None = None) -> dict[str, str]:
    base = dict(HTTP_HEADERS)
    if user_agent:
        base["User-Agent"] = user_agent
    return base


def parse_social_date(value: str | int | float | None) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value, tz=timezone.utc).replace(tzinfo=None)
        except (OSError, OverflowError, ValueError):
            return None
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        pass
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text[:19], fmt)
        except ValueError:
            continue
    return None


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def detect_platform(url: str) -> str:
    lower = (url or "").lower()
    if "twitter.com" in lower or "x.com" in lower:
        return "twitter"
    if "instagram.com" in lower:
        return "instagram"
    if "facebook.com" in lower or "fb.com" in lower:
        return "facebook"
    if "tiktok.com" in lower:
        return "tiktok"
    if "threads.net" in lower:
        return "threads"
    if "bsky.app" in lower:
        return "bluesky"
    if "youtube.com" in lower or "youtu.be" in lower:
        return "youtube"
    if "reddit.com" in lower:
        return "reddit"
    if "t.me" in lower:
        return "telegram"
    return "social"


def mention_id(url: str) -> str:
    digest = hashlib.sha256(url.strip().encode("utf-8")).hexdigest()
    return digest[:32]


def mentions_subject(text: str, subject: str, aliases: tuple[str, ...]) -> bool:
    haystack = (text or "").lower()
    needles = [subject.lower(), *[alias.lower() for alias in aliases if alias]]
    return any(needle in haystack for needle in needles)


def within_lookback(published_at: datetime | None, days: int, reference: datetime | None = None) -> bool:
    if published_at is None:
        return True
    ref = reference or datetime.utcnow()
    cutoff = ref - timedelta(days=days)
    return published_at >= cutoff
