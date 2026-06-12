from __future__ import annotations

from agenda_governador.social.config import SocialConfig


def build_search_queries(config: SocialConfig) -> list[str]:
    name = config.governor_name
    return [
        name,
        f'"{name}"',
        f'"{name}" Ceará',
        f'"{name}" governador',
        f'"{name}" Governo do Ceará',
        f"governador Ceará {name.split()[0]}",
        f"{name} agenda",
        f"{name} Fortaleza",
    ]


def build_platform_queries(config: SocialConfig, platform: str) -> list[str]:
    name = config.governor_name
    base = build_search_queries(config)
    if platform == "instagram":
        base.extend([
            f'"{name}" instagram',
            f"{name.split()[0]} instagram Ceará",
        ])
        if config.governor_instagram_handle:
            base.append(f"@{config.governor_instagram_handle}")
    elif platform == "twitter":
        base.extend([
            f'"{name}" twitter',
            f'"{name}" OR Elmano site:x.com',
        ])
    elif platform == "tiktok":
        base.extend([f'"{name}" tiktok', f"{name} tiktok Ceará"])
    elif platform == "youtube":
        base.extend([
            f'"{name}" entrevista',
            f'"{name}" discurso',
            f'"{name}" governo Ceará',
        ])
    return list(dict.fromkeys(q.strip() for q in base if q.strip()))
