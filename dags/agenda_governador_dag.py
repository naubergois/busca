from __future__ import annotations

import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from airflow import DAG
from airflow.operators.python import PythonOperator

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
if str(SRC_PATH) not in sys.path:
    sys.path.insert(0, str(SRC_PATH))

TIMEZONE = ZoneInfo("America/Fortaleza")
CRAWL_DAYS = 7


def crawl_agenda_governador(**context) -> dict:
    from agenda_governador.storage import run_crawl_and_store

    result = run_crawl_and_store(days=CRAWL_DAYS)
    if result["status"] != "success":
        raise RuntimeError(result.get("message") or "Falha na coleta da agenda")
    return result


def crawl_redes_sociais(**context) -> dict:
    from agenda_governador.storage import run_social_crawl_and_store

    result = run_social_crawl_and_store()
    if result["status"] not in {"success", "skipped"}:
        raise RuntimeError(result.get("message") or "Falha na coleta de redes sociais")
    return result


default_args = {
    "owner": "agenda-governador",
    "depends_on_past": False,
    "email_on_failure": False,
    "email_on_retry": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=10),
}

with DAG(
    dag_id="agenda_governador_elmano",
    description=(
        "Coleta a agenda oficial do governador Elmano de Freitas "
        "e menções em redes sociais (Twitter/X, Instagram, Reddit, etc.)"
    ),
    default_args=default_args,
    schedule="0 6,12,18 * * *",
    start_date=datetime(2026, 1, 1, tzinfo=TIMEZONE),
    catchup=False,
    tags=["agenda", "ceara", "governador", "crawler", "redes-sociais"],
) as dag:
    crawl_agenda = PythonOperator(
        task_id="crawl_agenda_oficial",
        python_callable=crawl_agenda_governador,
    )
    crawl_social = PythonOperator(
        task_id="crawl_redes_sociais",
        python_callable=crawl_redes_sociais,
    )
    crawl_agenda >> crawl_social
