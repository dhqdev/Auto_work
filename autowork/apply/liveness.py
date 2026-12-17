"""Antes de abrir o navegador: a vaga ainda está aberta? Uma requisição simples responde em menos de
um segundo em muitos sites, e poupa tempo e dinheiro de IA numa vaga encerrada."""

from __future__ import annotations

import re
from urllib.parse import urlsplit

import httpx

from autowork.sources.base import USER_AGENT

CLOSED_TEXT = re.compile(
    r"vaga (foi )?(encerrada|finalizada|expirada|n[ãa]o est[áa] mais dispon[íi]vel)|inscri[çc][õo]es (est[ãa]o )?encerradas"
    r"|esta vaga n[ãa]o existe|no longer (accepting applications|available|open)|this (job|position) (has been filled|is closed|is no longer)"
    r"|job (posting )?not found|posi[çc][ãa]o preenchida",
    re.IGNORECASE,
)


def is_closed(url: str, transport: httpx.BaseTransport | None = None) -> bool:
    """True só com um sinal claro de vaga encerrada; qualquer dúvida é False (a candidatura segue)."""
    if urlsplit(url).scheme not in ("http", "https"):
        return False
    try:
        with httpx.Client(timeout=10.0, follow_redirects=True, transport=transport, headers={"User-Agent": USER_AGENT}) as client:
            response = client.get(url)
    except httpx.HTTPError:
        return False
    final = str(response.url)
    host = (urlsplit(final).hostname or "").lower()
    if response.status_code in (404, 410):
        return True
    if "greenhouse.io" in host and "error=true" in final:
        return True
    if host == "apply.workable.com" and urlsplit(final).path.rstrip("/") == "/oops":
        return True
    if response.status_code == 200:
        # Só o texto que a pessoa vê: scripts e estilos ficam de fora (podem citar "encerrada" em outro contexto).
        visible = re.sub(r"<(script|style)\b.*?</\1>", " ", response.text[:400000], flags=re.IGNORECASE | re.DOTALL)
        if CLOSED_TEXT.search(visible):
            return True
    return False
