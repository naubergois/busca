# Agenda do Governador — Ceará

Dashboard e pipeline de coleta da agenda oficial do governador **Elmano de Freitas**, publicada em [ce.gov.br/agenda](https://www.ce.gov.br/agenda/), com monitoramento de **menções em redes sociais** (Twitter/X, Instagram, Reddit, YouTube e outras fontes públicas).

O crawler roda no **Apache Airflow** (3x ao dia) e persiste:

- compromissos de **amanhã e dos próximos 7 dias** (`agenda_events`)
- menções sobre o governador em redes sociais (`social_mentions`)

O dashboard Streamlit exibe a agenda e uma aba de redes sociais.

## Arquitetura

```mermaid
flowchart LR
    A[ce.gov.br/agenda] --> B[Crawler agenda]
    S[Twitter / Instagram / Reddit / ...] --> C[Crawler social]
    B --> D[(PostgreSQL)]
    C --> D
    E[Airflow Scheduler] --> B
    E --> C
    D --> F[Dashboard Streamlit]
```

## Pré-requisitos

- Docker e Docker Compose
- Ou Python 3.11+ para execução local

## Subir com Docker

```bash
cp .env.example .env
docker compose up -d --build
```

Serviços:

| Serviço | URL |
|---------|-----|
| Dashboard | http://localhost:8501 |
| Airflow | http://localhost:8080 (admin / admin) |
| PostgreSQL | localhost:5432 |

Na primeira execução, dispare manualmente a DAG `agenda_governador_elmano` no Airflow ou rode:

```bash
docker compose exec dashboard python /app/scripts/run_crawler.py
docker compose exec dashboard python /app/scripts/run_social_crawler.py
```

## Execução local (sem Docker)

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export DATABASE_URL=postgresql://agenda:agenda@localhost:5432/agenda_governador

# Agenda oficial — teste sem banco
python scripts/run_crawler.py --dry-run

# Agenda oficial — coleta e grava
python scripts/run_crawler.py

# Redes sociais — teste sem banco
python scripts/run_social_crawler.py --dry-run

# Redes sociais — coleta e grava
python scripts/run_social_crawler.py

# Dashboard
streamlit run dashboard/app.py
```

## DAG Airflow

- **ID:** `agenda_governador_elmano`
- **Schedule:** 06:00, 12:00 e 18:00 (horário do scheduler; configure timezone no Airflow)
- **Tasks:**
  1. `crawl_agenda_oficial` — amanhã + 7 dias em `ce.gov.br/agenda`
  2. `crawl_redes_sociais` — menções sobre Elmano de Freitas em redes públicas

## Redes sociais

Coleta adaptada do projeto **Eleicoes** (`social_free_providers` / `social_free_collector`):

| Plataforma | Método |
|------------|--------|
| Twitter/X | Nitter RSS + DuckDuckGo (`site:twitter.com`, `site:x.com`) |
| Instagram | DuckDuckGo + perfil configurável |
| Reddit | API JSON pública |
| YouTube | Invidious + DuckDuckGo |
| Bluesky, Mastodon, Lemmy, Telegram, Threads, TikTok | APIs públicas ou DDG |

Variáveis em `.env` (ver `.env.example`):

- `SOCIAL_CRAWL_ENABLED` — liga/desliga a coleta social
- `GOVERNOR_NAME`, `GOVERNOR_ALIASES`, `GOVERNOR_INSTAGRAM_HANDLE`
- `SOCIAL_PLATFORMS`, `SOCIAL_MAX_RESULTS_PER_QUERY`, `SOCIAL_DAYS_LOOKBACK`
- `NITTER_INSTANCES`, `MASTODON_INSTANCES`, etc.

## Estrutura

```
dags/                         DAG do Airflow
src/agenda_governador/        Crawler agenda, storage, modelos
src/agenda_governador/social/ Coleta em redes sociais
dashboard/                    App Streamlit (agenda + redes)
scripts/                      CLI de coleta manual
infra/postgres/               Init do banco Airflow
```

## Observações

- A agenda oficial pode ser alterada a qualquer momento; os dados exibidos refletem a última coleta bem-sucedida.
- Compromissos removidos na fonte são marcados como inativos no banco (`is_active = false`).
- A coleta social usa fontes públicas/best-effort; instâncias Nitter e DDG podem falhar intermitentemente.
- Respeite termos de uso das plataformas e limites de rate nas APIs públicas.
