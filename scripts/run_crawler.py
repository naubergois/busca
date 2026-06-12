#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_PATH))

from agenda_governador.crawler import AgendaCrawler  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Coleta a agenda do governador do Ceará")
    parser.add_argument("--days", type=int, default=7, help="Dias a partir de amanhã")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas busca e imprime JSON, sem gravar no banco",
    )
    args = parser.parse_args()

    if args.dry_run:
        crawler = AgendaCrawler()
        events, run = crawler.crawl(days=args.days)
        payload = {
            "run": {
                "status": run.status,
                "events_found": run.events_found,
                "message": run.message,
            },
            "events": [event.to_dict() for event in events],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if run.status == "success" else 1

    from agenda_governador.storage import run_crawl_and_store  # noqa: E402

    result = run_crawl_and_store(days=args.days)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
