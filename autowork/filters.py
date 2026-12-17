"""Filtros sem IA: rápidos, de graça e explicáveis. Decidem o que nem vale a pena mostrar à IA."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from autowork.config import TERMS_RESTRICTED, SearchSettings, allowed_restricted_hosts
from autowork.models import Job, normalize

# Restrições de vagas remotas que aceitam quem mora no Brasil.
OPEN_REGIONS = (
    "worldwide", "anywhere", "global", "latam", "latin america", "america latina", "south america", "americas",
    "brazil", "brasil", "remote", "remoto", "emea americas",
)


@dataclass
class Verdict:
    keep: bool
    reason: str = ""


def _contains_all(text: str, phrase: str) -> bool:
    words = normalize(phrase).split()
    return bool(words) and all(re.search(rf"(?<![a-z0-9]){re.escape(word)}(?![a-z0-9])", text) for word in words)


def restricted_host(url: str) -> str:
    """O site restrito (termos proíbem robôs) a que o link pertence, ou ""."""
    host = (urlsplit(url).hostname or "").lower()
    for restricted in TERMS_RESTRICTED:
        if host == restricted or host.endswith("." + restricted):
            return restricted
    return ""


def blocked_host(url: str, allowed: set[str] | frozenset[str] = frozenset()) -> str:
    """O site restrito do link, se você não o liberou em search.sites (accept_terms_risk)."""
    restricted = restricted_host(url)
    return restricted if restricted and restricted not in allowed else ""


def region_accepts(region: str, country: str) -> bool:
    """Se uma vaga remota restrita a `region` aceita quem mora em `country`."""
    text = normalize(region)
    if not text:
        return True
    if normalize(country) and normalize(country) in text:
        return True
    return any(open_region in text for open_region in OPEN_REGIONS)


def judge(job: Job, settings: SearchSettings, country: str = "Brasil", now: datetime | None = None) -> Verdict:
    title = normalize(job.title)
    if not title:
        return Verdict(False, "sem título")
    allowed = allowed_restricted_hosts(settings)
    if blocked := blocked_host(job.apply_url, allowed) or blocked_host(job.url, allowed):
        return Verdict(False, f"o site {blocked} proíbe robôs nos termos de uso (libere em Fontes, por sua conta e risco)")
    for word in settings.exclude_keywords:
        if _contains_all(title, word):
            return Verdict(False, f"título tem '{word}'")
    company = normalize(job.company)
    for excluded in settings.exclude_companies:
        if normalize(excluded) and normalize(excluded) == company:
            return Verdict(False, f"empresa excluída: {job.company}")
    if settings.keywords:
        in_title = any(_contains_all(title, keyword) for keyword in settings.keywords)
        if not in_title:
            # Fontes que já buscaram pela palavra no servidor: aceita se ela aparece no começo da descrição.
            searched = bool(job.extra.get("server_side_search"))
            head = normalize(job.description[:3000])
            if not (searched and any(_contains_all(head, keyword) for keyword in settings.keywords)):
                return Verdict(False, "título não bate com as palavras-chave")
    if job.posted_at and settings.max_age_days:
        now = now or datetime.now(UTC)
        posted = job.posted_at if job.posted_at.tzinfo else job.posted_at.replace(tzinfo=UTC)
        if now - posted > timedelta(days=settings.max_age_days):
            return Verdict(False, f"publicada há mais de {settings.max_age_days} dias")
    if settings.remote_only and not job.remote:
        return Verdict(False, "não é remota")
    if job.remote:
        if not settings.accept_remote and not settings.remote_only:
            return Verdict(False, "remota, e você não aceita remoto")
        if not region_accepts(job.region, country):
            return Verdict(False, f"remota só para: {job.region}")
        return Verdict(True)
    if settings.locations:
        place = normalize(job.location)
        if not place:
            return Verdict(True)  # sem local informado: a IA decide
        if not any(normalize(location) and normalize(location) in place for location in settings.locations):
            return Verdict(False, f"local fora da sua lista: {job.location}")
    return Verdict(True)
