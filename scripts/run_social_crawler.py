#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = PROJECT_ROOT / "src"
sys.path.insert(0, str(SRC_PATH))

from agenda_governador.social.collector import SocialCollector  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Coleta menções do governador Elmano de Freitas em redes sociais"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Apenas busca e imprime JSON, sem gravar no banco",
    )
    parser.add_argument(
        "--platform",
        action="append",
        help="Limita a plataforma (twitter, instagram, reddit, ...). Repita para várias.",
    )
    args = parser.parse_args()

    if args.dry_run:
        from agenda_governador.social.config import SocialConfig

        config = SocialConfig.from_env()
        if args.platform:
            config = SocialConfig(
                enabled=config.enabled,
                governor_name=config.governor_name,
                governor_aliases=config.governor_aliases,
                governor_instagram_handle=config.governor_instagram_handle,
                platforms=tuple(args.platform),
                max_results_per_query=config.max_results_per_query,
                days_lookback=config.days_lookback,
                nitter_instances=config.nitter_instances,
                mastodon_instances=config.mastodon_instances,
                lemmy_instances=config.lemmy_instances,
                invidious_instances=config.invidious_instances,
                user_agent=config.user_agent,
            )
        collector = SocialCollector(config=config)
        mentions, run = collector.collect()
        payload = {
            "run": {
                "status": run.status,
                "mentions_found": run.mentions_found,
                "platforms_requested": run.platforms_requested,
                "message": run.message,
            },
            "mentions": [mention.to_dict() for mention in mentions],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        return 0 if run.status in {"success", "skipped"} else 1

    from agenda_governador.storage import run_social_crawl_and_store  # noqa: E402

    result = run_social_crawl_and_store()
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] in {"success", "skipped"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
