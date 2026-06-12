from __future__ import annotations

import os
from contextlib import contextmanager
from datetime import date, datetime
from typing import Iterator

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

from agenda_governador.crawler import event_id
from agenda_governador.models import AgendaEvent, CrawlRun, SocialCrawlRun, SocialMention
from agenda_governador.social.utils import mention_id

DEFAULT_DATABASE_URL = "postgresql://agenda:agenda@localhost:5432/agenda_governador"


class AgendaStorage:
    def __init__(self, database_url: str | None = None) -> None:
        self.database_url = database_url or os.getenv("DATABASE_URL", DEFAULT_DATABASE_URL)

    @contextmanager
    def connection(self):
        conn = psycopg2.connect(self.database_url)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS crawl_runs (
                        id SERIAL PRIMARY KEY,
                        started_at TIMESTAMPTZ NOT NULL,
                        finished_at TIMESTAMPTZ NOT NULL,
                        days_requested INT NOT NULL,
                        events_found INT NOT NULL,
                        status TEXT NOT NULL,
                        message TEXT
                    );

                    CREATE TABLE IF NOT EXISTS agenda_events (
                        id TEXT PRIMARY KEY,
                        event_date DATE NOT NULL,
                        weekday TEXT,
                        event_time TEXT,
                        title TEXT NOT NULL,
                        location TEXT,
                        url TEXT,
                        source TEXT NOT NULL DEFAULT 'ce.gov.br',
                        description TEXT,
                        published_at TIMESTAMPTZ,
                        fingerprint TEXT NOT NULL,
                        first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        is_active BOOLEAN NOT NULL DEFAULT TRUE
                    );

                    ALTER TABLE agenda_events ADD COLUMN IF NOT EXISTS description TEXT;
                    ALTER TABLE agenda_events ADD COLUMN IF NOT EXISTS published_at TIMESTAMPTZ;

                    CREATE INDEX IF NOT EXISTS idx_agenda_events_date
                        ON agenda_events (event_date);
                    CREATE INDEX IF NOT EXISTS idx_agenda_events_active_date
                        ON agenda_events (is_active, event_date);
                    CREATE INDEX IF NOT EXISTS idx_agenda_events_source
                        ON agenda_events (source, event_date);

                    CREATE TABLE IF NOT EXISTS social_crawl_runs (
                        id SERIAL PRIMARY KEY,
                        started_at TIMESTAMPTZ NOT NULL,
                        finished_at TIMESTAMPTZ NOT NULL,
                        platforms_requested INT NOT NULL,
                        mentions_found INT NOT NULL,
                        status TEXT NOT NULL,
                        message TEXT
                    );

                    CREATE TABLE IF NOT EXISTS social_mentions (
                        id TEXT PRIMARY KEY,
                        url TEXT NOT NULL UNIQUE,
                        title TEXT NOT NULL,
                        summary TEXT,
                        platform TEXT NOT NULL,
                        provider TEXT NOT NULL,
                        query_used TEXT,
                        handle TEXT,
                        published_at TIMESTAMPTZ,
                        first_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        is_active BOOLEAN NOT NULL DEFAULT TRUE
                    );

                    CREATE INDEX IF NOT EXISTS idx_social_mentions_platform
                        ON social_mentions (platform, is_active);
                    CREATE INDEX IF NOT EXISTS idx_social_mentions_published
                        ON social_mentions (published_at DESC NULLS LAST);
                    """
                )

    def save_crawl(self, events: list[AgendaEvent], run: CrawlRun) -> int:
        self.init_schema()
        now = datetime.utcnow()
        events_by_source: dict[str, list[AgendaEvent]] = {}
        for event in events:
            events_by_source.setdefault(event.source, []).append(event)

        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO crawl_runs
                        (started_at, finished_at, days_requested, events_found, status, message)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        run.started_at,
                        run.finished_at,
                        run.days_requested,
                        run.events_found,
                        run.status,
                        run.message,
                    ),
                )
                run_id = cur.fetchone()[0]

                if events:
                    rows = [
                        (
                            event_id(event),
                            event.event_date,
                            event.weekday,
                            event.time,
                            event.title,
                            event.location,
                            event.url,
                            event.source,
                            event.description,
                            event.published_at,
                            event.fingerprint,
                            now,
                            now,
                            True,
                        )
                        for event in events
                    ]
                    execute_values(
                        cur,
                        """
                        INSERT INTO agenda_events (
                            id, event_date, weekday, event_time, title, location, url,
                            source, description, published_at, fingerprint,
                            first_seen_at, last_seen_at, is_active
                        ) VALUES %s
                        ON CONFLICT (id) DO UPDATE SET
                            weekday = EXCLUDED.weekday,
                            event_time = EXCLUDED.event_time,
                            title = EXCLUDED.title,
                            location = EXCLUDED.location,
                            url = EXCLUDED.url,
                            description = EXCLUDED.description,
                            published_at = EXCLUDED.published_at,
                            last_seen_at = EXCLUDED.last_seen_at,
                            is_active = TRUE
                        """,
                        rows,
                    )

                for source, source_events in events_by_source.items():
                    target_dates = sorted({event.event_date for event in source_events})
                    if not target_dates:
                        continue
                    cur.execute(
                        """
                        UPDATE agenda_events
                        SET is_active = FALSE
                        WHERE source = %s
                          AND event_date = ANY(%s)
                          AND id NOT IN (SELECT unnest(%s::text[]))
                        """,
                        (
                            source,
                            target_dates,
                            [event_id(event) for event in source_events],
                        ),
                    )

                return run_id

    def get_events_between(self, start: date, end: date) -> list[dict]:
        self.init_schema()
        with self.connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT
                        id,
                        event_date,
                        weekday,
                        event_time,
                        title,
                        location,
                        url,
                        source,
                        description,
                        published_at,
                        last_seen_at
                    FROM agenda_events
                    WHERE is_active = TRUE
                      AND event_date BETWEEN %s AND %s
                    ORDER BY event_date, event_time NULLS LAST, title
                    """,
                    (start, end),
                )
                return [dict(row) for row in cur.fetchall()]

    def get_last_crawl(self) -> dict | None:
        self.init_schema()
        with self.connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM crawl_runs
                    ORDER BY finished_at DESC
                    LIMIT 1
                    """
                )
                row = cur.fetchone()
                return dict(row) if row else None

    def save_social_crawl(self, mentions: list[SocialMention], run: SocialCrawlRun) -> int:
        self.init_schema()
        now = datetime.utcnow()
        active_ids = [mention_id(mention.url) for mention in mentions]

        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO social_crawl_runs
                        (started_at, finished_at, platforms_requested, mentions_found, status, message)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id
                    """,
                    (
                        run.started_at,
                        run.finished_at,
                        run.platforms_requested,
                        run.mentions_found,
                        run.status,
                        run.message,
                    ),
                )
                run_id = cur.fetchone()[0]

                if mentions:
                    rows = [
                        (
                            mention_id(mention.url),
                            mention.url,
                            mention.title,
                            mention.summary,
                            mention.platform,
                            mention.provider,
                            mention.query_used,
                            mention.handle,
                            mention.published_at,
                            now,
                            now,
                            True,
                        )
                        for mention in mentions
                    ]
                    execute_values(
                        cur,
                        """
                        INSERT INTO social_mentions (
                            id, url, title, summary, platform, provider, query_used,
                            handle, published_at, first_seen_at, last_seen_at, is_active
                        ) VALUES %s
                        ON CONFLICT (id) DO UPDATE SET
                            title = EXCLUDED.title,
                            summary = EXCLUDED.summary,
                            platform = EXCLUDED.platform,
                            provider = EXCLUDED.provider,
                            query_used = EXCLUDED.query_used,
                            handle = EXCLUDED.handle,
                            published_at = COALESCE(EXCLUDED.published_at, social_mentions.published_at),
                            last_seen_at = EXCLUDED.last_seen_at,
                            is_active = TRUE
                        """,
                        rows,
                    )

                if active_ids:
                    cur.execute(
                        """
                        UPDATE social_mentions
                        SET is_active = FALSE
                        WHERE id NOT IN (SELECT unnest(%s::text[]))
                          AND last_seen_at < %s - INTERVAL '14 days'
                        """,
                        (active_ids, now),
                    )

                return run_id

    def get_social_mentions(
        self,
        *,
        platform: str | None = None,
        limit: int = 100,
    ) -> list[dict]:
        self.init_schema()
        with self.connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                if platform:
                    cur.execute(
                        """
                        SELECT *
                        FROM social_mentions
                        WHERE is_active = TRUE AND platform = %s
                        ORDER BY published_at DESC NULLS LAST, last_seen_at DESC
                        LIMIT %s
                        """,
                        (platform, limit),
                    )
                else:
                    cur.execute(
                        """
                        SELECT *
                        FROM social_mentions
                        WHERE is_active = TRUE
                        ORDER BY published_at DESC NULLS LAST, last_seen_at DESC
                        LIMIT %s
                        """,
                        (limit,),
                    )
                return [dict(row) for row in cur.fetchall()]

    def get_social_stats(self) -> dict:
        self.init_schema()
        with self.connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT platform, COUNT(*) AS total
                    FROM social_mentions
                    WHERE is_active = TRUE
                    GROUP BY platform
                    ORDER BY total DESC
                    """
                )
                by_platform = {row["platform"]: row["total"] for row in cur.fetchall()}
                cur.execute(
                    """
                    SELECT *
                    FROM social_crawl_runs
                    ORDER BY finished_at DESC
                    LIMIT 1
                    """
                )
                last_run = cur.fetchone()
                return {
                    "by_platform": by_platform,
                    "total": sum(by_platform.values()),
                    "last_run": dict(last_run) if last_run else None,
                }

    def get_last_social_crawl(self) -> dict | None:
        self.init_schema()
        with self.connection() as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(
                    """
                    SELECT *
                    FROM social_crawl_runs
                    ORDER BY finished_at DESC
                    LIMIT 1
                    """
                )
                row = cur.fetchone()
                return dict(row) if row else None


def run_crawl_and_store(days: int = 7, database_url: str | None = None) -> dict:
    from agenda_governador.multi_crawler import MultiSourceCrawler

    crawler = MultiSourceCrawler(days=days)
    storage = AgendaStorage(database_url=database_url)
    events, run = crawler.crawl()
    run_id = storage.save_crawl(events, run)
    return {
        "run_id": run_id,
        "events_found": len(events),
        "status": run.status,
        "message": run.message,
        "sources": _count_by_source(events),
    }


def _count_by_source(events: list[AgendaEvent]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for event in events:
        counts[event.source] = counts.get(event.source, 0) + 1
    return counts


def run_social_crawl_and_store(database_url: str | None = None) -> dict:
    from agenda_governador.social.collector import run_social_crawl

    storage = AgendaStorage(database_url=database_url)
    mentions, run = run_social_crawl()
    run_id = storage.save_social_crawl(mentions, run)
    return {
        "run_id": run_id,
        "mentions_found": len(mentions),
        "status": run.status,
        "message": run.message,
        "platforms_requested": run.platforms_requested,
    }
