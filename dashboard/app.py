from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

from agenda_governador.storage import AgendaStorage  # noqa: E402

TIMEZONE = ZoneInfo("America/Fortaleza")
WEEKDAY_PT = {
    0: "Segunda-feira",
    1: "Terça-feira",
    2: "Quarta-feira",
    3: "Quinta-feira",
    4: "Sexta-feira",
    5: "Sábado",
    6: "Domingo",
}
PLATFORM_LABELS = {
    "twitter": "X / Twitter",
    "instagram": "Instagram",
    "reddit": "Reddit",
    "youtube": "YouTube",
    "bluesky": "Bluesky",
    "mastodon": "Mastodon",
    "telegram": "Telegram",
    "threads": "Threads",
    "tiktok": "TikTok",
    "facebook": "Facebook",
    "lemmy": "Lemmy",
    "social": "Outras",
}


def format_date(value) -> str:
    if hasattr(value, "strftime"):
        return value.strftime("%d/%m/%Y")
    return str(value)


def format_datetime(value) -> str:
    if value is None:
        return "—"
    if hasattr(value, "astimezone"):
        return value.astimezone(TIMEZONE).strftime("%d/%m/%Y %H:%M")
    return str(value)


def main() -> None:
    st.set_page_config(
        page_title="Agenda do Governador - Ceará",
        page_icon="📅",
        layout="wide",
    )

    st.title("Agenda do Governador Elmano de Freitas")
    st.caption(
        "Monitoramento da agenda oficial e menções em redes sociais "
        "(Twitter/X, Instagram, Reddit, YouTube e outras fontes públicas)."
    )

    storage = AgendaStorage(database_url=os.getenv("DATABASE_URL"))
    tab_agenda, tab_social = st.tabs(["📅 Agenda oficial", "📱 Redes sociais"])

    with tab_agenda:
        _render_agenda_tab(storage)

    with tab_social:
        _render_social_tab(storage)


def _render_agenda_tab(storage: AgendaStorage) -> None:
    today = datetime.now(TIMEZONE).date()
    tomorrow = today + timedelta(days=1)
    week_end = tomorrow + timedelta(days=6)

    last_crawl = storage.get_last_crawl()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Hoje", format_date(today))
    col2.metric("Amanhã", format_date(tomorrow))
    col3.metric("Período monitorado", f"{format_date(tomorrow)} → {format_date(week_end)}")
    if last_crawl:
        col4.metric(
            "Última coleta",
            last_crawl["finished_at"].astimezone(TIMEZONE).strftime("%d/%m %H:%M"),
            delta=last_crawl["status"],
        )
    else:
        col4.metric("Última coleta", "—", delta="sem dados")

    events = storage.get_events_between(tomorrow, week_end)
    if not events:
        st.warning(
            "Nenhum compromisso encontrado no banco para amanhã e a próxima semana. "
            "Execute a DAG no Airflow ou rode `python scripts/run_crawler.py`."
        )
        return

    df = pd.DataFrame(events)
    df["event_date"] = pd.to_datetime(df["event_date"]).dt.date
    df["weekday_label"] = pd.to_datetime(df["event_date"]).dt.weekday.map(WEEKDAY_PT)

    tomorrow_events = df[df["event_date"] == tomorrow]
    week_events = df[df["event_date"] > tomorrow]

    st.subheader(f"Amanhã — {WEEKDAY_PT[tomorrow.weekday()]}, {format_date(tomorrow)}")
    if tomorrow_events.empty:
        st.info("Nenhum compromisso previsto para amanhã.")
    else:
        _render_event_cards(tomorrow_events)

    st.subheader(f"Próximos dias — até {format_date(week_end)}")
    if week_events.empty:
        st.info("Nenhum compromisso previsto nos demais dias da semana monitorada.")
    else:
        for event_date, group in week_events.groupby("event_date"):
            label = WEEKDAY_PT[event_date.weekday()]
            st.markdown(f"**{label}, {format_date(event_date)}**")
            _render_event_cards(group)
            st.divider()

    with st.expander("Ver tabela completa"):
        display = df[
            ["event_date", "weekday_label", "event_time", "title", "location", "url"]
        ].rename(
            columns={
                "event_date": "Data",
                "weekday_label": "Dia",
                "event_time": "Horário",
                "title": "Compromisso",
                "location": "Local",
                "url": "Link",
            }
        )
        st.dataframe(display, use_container_width=True, hide_index=True)


def _render_social_tab(storage: AgendaStorage) -> None:
    stats = storage.get_social_stats()
    last_run = stats.get("last_run")

    col1, col2, col3 = st.columns(3)
    col1.metric("Menções ativas", stats.get("total", 0))
    col2.metric(
        "Plataformas",
        len(stats.get("by_platform", {})),
    )
    if last_run:
        col3.metric(
            "Última coleta social",
            last_run["finished_at"].astimezone(TIMEZONE).strftime("%d/%m %H:%M"),
            delta=last_run["status"],
        )
    else:
        col3.metric("Última coleta social", "—", delta="sem dados")

    by_platform = stats.get("by_platform", {})
    if by_platform:
        platform_df = pd.DataFrame(
            [
                {
                    "Plataforma": PLATFORM_LABELS.get(platform, platform),
                    "Menções": count,
                }
                for platform, count in by_platform.items()
            ]
        )
        st.bar_chart(platform_df.set_index("Plataforma"))

    platforms = ["Todas", *sorted(by_platform.keys())]
    selected = st.selectbox(
        "Filtrar por plataforma",
        platforms,
        format_func=lambda p: PLATFORM_LABELS.get(p, p) if p != "Todas" else p,
    )
    platform_filter = None if selected == "Todas" else selected
    mentions = storage.get_social_mentions(platform=platform_filter, limit=200)

    if not mentions:
        st.warning(
            "Nenhuma menção social no banco. "
            "Execute `python scripts/run_social_crawler.py` ou aguarde a task "
            "`crawl_redes_sociais` no Airflow."
        )
        return

    st.subheader("Menções recentes sobre o governador")
    for mention in mentions:
        platform = mention.get("platform") or "social"
        platform_label = PLATFORM_LABELS.get(platform, platform)
        title = mention.get("title") or "Sem título"
        url = mention.get("url")
        handle = mention.get("handle")
        published = format_datetime(mention.get("published_at"))
        provider = mention.get("provider") or "—"

        header = f"**{platform_label}**"
        if handle:
            header += f" · {handle}"
        header += f" · {published}"
        st.markdown(header)
        if url:
            st.markdown(f"[{title}]({url})")
        else:
            st.markdown(title)
        summary = (mention.get("summary") or "").strip()
        if summary:
            st.caption(summary[:280] + ("…" if len(summary) > 280 else ""))
        st.caption(f"Fonte: {provider}")
        st.divider()

    with st.expander("Ver tabela completa"):
        table = pd.DataFrame(mentions)
        if not table.empty:
            table["platform"] = table["platform"].map(lambda p: PLATFORM_LABELS.get(p, p))
            display = table[
                ["platform", "title", "handle", "published_at", "provider", "url"]
            ].rename(
                columns={
                    "platform": "Plataforma",
                    "title": "Título",
                    "handle": "Conta",
                    "published_at": "Publicado em",
                    "provider": "Coletor",
                    "url": "Link",
                }
            )
            st.dataframe(display, use_container_width=True, hide_index=True)


def _render_event_cards(group: pd.DataFrame) -> None:
    for _, row in group.iterrows():
        time_label = row["event_time"] or "Horário não informado"
        location = row["location"] or "Local não informado"
        title = row["title"]
        url = row.get("url")

        card_cols = st.columns([1, 6])
        with card_cols[0]:
            st.markdown(f"### {time_label}")
        with card_cols[1]:
            if url:
                st.markdown(f"**[{title}]({url})**")
            else:
                st.markdown(f"**{title}**")
            st.caption(f"📍 {location}")


if __name__ == "__main__":
    main()
