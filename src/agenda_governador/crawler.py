from __future__ import annotations

import hashlib
import logging
import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from bs4 import BeautifulSoup

from agenda_governador.models import AgendaEvent, CrawlRun

logger = logging.getLogger(__name__)

BASE_URL = "https://www.ce.gov.br/agenda"
USER_AGENT = (
    "AgendaGovernadorBot/0.1 (+monitoramento interno; contato: dados abertos ce.gov.br)"
)
TIMEZONE = ZoneInfo("America/Fortaleza")


class AgendaCrawler:
    def __init__(self, base_url: str = BASE_URL, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def target_dates(self, reference: date | None = None, days_ahead: int = 7) -> list[date]:
        """Retorna amanhã e os próximos `days_ahead - 1` dias (7 dias no total)."""
        today = reference or datetime.now(TIMEZONE).date()
        start = today + timedelta(days=1)
        return [start + timedelta(days=offset) for offset in range(days_ahead)]

    def fetch_day(self, target_date: date) -> list[AgendaEvent]:
        params = {
            "dia": target_date.day,
            "mes": target_date.month,
            "agenda_view": "dia",
        }

        url = self.base_url
        logger.info("Buscando agenda de %s em %s", target_date.isoformat(), url)

        with httpx.Client(
            headers={"User-Agent": USER_AGENT},
            timeout=self.timeout,
            follow_redirects=True,
        ) as client:
            response = client.get(url, params=params)
            response.raise_for_status()

        return self.parse_events(response.text, fallback_date=target_date)

    def fetch_range(self, days: int = 7) -> list[AgendaEvent]:
        dates = self.target_dates(days_ahead=days)
        events: list[AgendaEvent] = []
        for target_date in dates:
            try:
                events.extend(self.fetch_day(target_date))
            except httpx.HTTPError as exc:
                logger.exception("Falha ao buscar %s: %s", target_date, exc)
        return events

    def crawl(self, days: int = 7) -> tuple[list[AgendaEvent], CrawlRun]:
        started_at = datetime.now(TIMEZONE)
        try:
            events = self.fetch_range(days=days)
            status = "success"
            message = None
        except Exception as exc:  # noqa: BLE001 - persistimos falha no run log
            events = []
            status = "failed"
            message = str(exc)
            logger.exception("Crawler falhou")

        finished_at = datetime.now(TIMEZONE)
        run = CrawlRun(
            started_at=started_at,
            finished_at=finished_at,
            days_requested=days,
            events_found=len(events),
            status=status,
            message=message,
        )
        return events, run

    @staticmethod
    def parse_events(html: str, fallback_date: date) -> list[AgendaEvent]:
        soup = BeautifulSoup(html, "lxml")
        cards = soup.select(".agenda-evento-card")
        if not cards:
            return AgendaCrawler._parse_flat_items(soup, fallback_date)

        events: list[AgendaEvent] = []
        for card in cards:
            weekday_el = card.select_one(".agenda-evento-dia-semana")
            date_el = card.select_one(".agenda-evento-dia-data")
            event_date = AgendaCrawler._parse_card_date(date_el, fallback_date)

            for item in card.select(".agenda-evento-item"):
                parsed = AgendaCrawler._parse_item(
                    item,
                    event_date=event_date,
                    weekday=weekday_el.get_text(strip=True) if weekday_el else None,
                )
                if parsed:
                    events.append(parsed)
        return events

    @staticmethod
    def _parse_flat_items(soup: BeautifulSoup, fallback_date: date) -> list[AgendaEvent]:
        events: list[AgendaEvent] = []
        for item in soup.select(".agenda-evento-item"):
            parsed = AgendaCrawler._parse_item(item, event_date=fallback_date, weekday=None)
            if parsed:
                events.append(parsed)
        return events

    @staticmethod
    def _parse_item(
        item,
        event_date: date,
        weekday: str | None,
    ) -> AgendaEvent | None:
        time_el = item.select_one(".agenda-evento-item-horario")
        title_el = item.select_one(".evento-titulo-link") or item.select_one(".evento-titulo")
        local_el = item.select_one(".evento-local span:last-child")

        title = title_el.get_text(" ", strip=True) if title_el else ""
        if not title:
            return None

        url = title_el.get("href") if title_el and title_el.name == "a" else None
        if not url and title_el:
            link = title_el.find("a")
            url = link.get("href") if link else None

        return AgendaEvent(
            event_date=event_date,
            weekday=weekday,
            time=time_el.get_text(strip=True) if time_el else None,
            title=title,
            location=local_el.get_text(strip=True) if local_el else None,
            url=url,
        )

    @staticmethod
    def _parse_card_date(date_el, fallback_date: date) -> date:
        if not date_el:
            return fallback_date

        raw = date_el.get_text(strip=True)
        try:
            day, month = raw.split("/")
            return date(fallback_date.year, int(month), int(day))
        except (ValueError, TypeError):
            return fallback_date


def event_id(event: AgendaEvent) -> str:
    digest = hashlib.sha256(event.fingerprint.encode("utf-8")).hexdigest()
    return digest[:32]
