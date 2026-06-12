from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class SocialProfile:
    platform: str
    label: str
    handle: str | None = None
    url: str | None = None
    youtube_channel_id: str | None = None


GOVERNADOR_NAME = "Elmano de Freitas"

SOCIAL_PROFILES: list[SocialProfile] = [
    SocialProfile("twitter", "Governo do Ceará (X)", "governodoceara", "https://x.com/governodoceara"),
    SocialProfile("twitter", "Elmano de Freitas (X)", "elmanooficial", "https://x.com/elmanooficial"),
    SocialProfile(
        "youtube",
        "Elmano de Freitas (YouTube)",
        "ElmanodeFreitas",
        "https://www.youtube.com/@ElmanodeFreitas",
        youtube_channel_id="UCqLEDlW0psAlUbwgUf7k7Dg",
    ),
    SocialProfile(
        "instagram",
        "Elmano de Freitas (Instagram)",
        "elmanofreitas",
        "https://www.instagram.com/elmanofreitas/",
    ),
    SocialProfile(
        "facebook",
        "Elmano de Freitas (Facebook)",
        "elmanodefreitas",
        "https://www.facebook.com/elmanodefreitas/",
    ),
    SocialProfile(
        "facebook",
        "Governo do Ceará (Facebook)",
        "governodoceara",
        "https://www.facebook.com/governodoceara/",
    ),
]

GOOGLE_SEARCH_QUERIES = [
    '"Elmano de Freitas" agenda governador Ceará',
    '"Elmano de Freitas" compromisso amanhã Ceará',
    "agenda governador Ceará site:ce.gov.br",
    "Elmano de Freitas site:youtube.com agenda OR live OR entrevista",
    "Elmano de Freitas site:instagram.com OR site:facebook.com agenda",
]

AGENDA_KEYWORDS = (
    "agenda",
    "compromisso",
    "compromissos",
    "reunião",
    "reuniao",
    "inaugura",
    "visita",
    "cumpre",
    "participa",
    "encontro",
    "live",
    "transmissão",
    "transmissao",
    "cerimônia",
    "cerimonia",
    "missão",
    "missao",
    "viagem",
    "evento",
)

GMAIL_IMAP_HOST = "imap.gmail.com"
GMAIL_SEARCH_KEYWORDS = ("agenda", "compromisso", "elmano", "governador", "ceará", "ceara")
