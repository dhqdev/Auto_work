"""O que toda fonte de vagas compartilha: um cliente HTTP educado (limite de ritmo, cache e novas
tentativas) e o formato da busca."""

from __future__ import annotations

import hashlib
import html
import json
import re
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

from autowork import __version__
from autowork.models import Job

USER_AGENT = f"Auto_work/{__version__} (assistente pessoal de busca de vagas)"


@dataclass
class SearchQuery:
    keywords: list[str]
    locations: list[str] = field(default_factory=list)
    remote_only: bool = False
    max_results: int = 100
    max_age_days: int = 21
    companies: list[str] = field(default_factory=list)
    options: dict[str, str] = field(default_factory=dict)


class SourceError(Exception):
    pass


class Http:
    """GET com JSON, educado com os sites: espera entre pedidos ao mesmo host, guarda respostas em
    cache por um tempo e tenta de novo quando o site pede calma (429) ou falha (5xx)."""

    def __init__(
        self,
        cache_dir: Path | None = None,
        cache_minutes: int = 60,
        requests_per_minute: int = 30,
        transport: httpx.BaseTransport | None = None,
        sleep=time.sleep,
    ) -> None:
        self.cache_dir = cache_dir
        self.cache_seconds = cache_minutes * 60
        self.interval = 60.0 / max(1, requests_per_minute)
        self._last: dict[str, float] = {}
        self._lock = threading.Lock()
        self._sleep = sleep
        self.client = httpx.Client(
            timeout=30.0,
            follow_redirects=True,
            transport=transport,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
        )

    def close(self) -> None:
        self.client.close()

    def _wait_turn(self, host: str) -> None:
        with self._lock:
            elapsed = time.monotonic() - self._last.get(host, 0.0)
            if elapsed < self.interval:
                self._sleep(self.interval - elapsed)
            self._last[host] = time.monotonic()

    def _cache_file(self, url: str, params: dict[str, Any] | None) -> Path | None:
        if not self.cache_dir or self.cache_seconds <= 0:
            return None
        key = hashlib.sha1((url + json.dumps(params or {}, sort_keys=True)).encode()).hexdigest()
        return self.cache_dir / f"{key}.json"

    def get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        cached = self._cache_file(url, params)
        if cached and cached.is_file() and time.time() - cached.stat().st_mtime < self.cache_seconds:
            try:
                return json.loads(cached.read_text(encoding="utf-8"))
            except ValueError:
                pass
        host = urlsplit(url).hostname or ""
        last_error = ""
        for wait in (5.0, 15.0, 30.0, None):
            self._wait_turn(host)
            try:
                response = self.client.get(url, params=params)
            except httpx.TransportError as error:
                last_error = str(error)
                if wait is None:
                    break
                self._sleep(wait)
                continue
            if response.status_code == 200:
                data = response.json()
                if cached:
                    cached.parent.mkdir(parents=True, exist_ok=True)
                    cached.write_text(json.dumps(data), encoding="utf-8")
                return data
            if response.status_code == 404:
                raise SourceError(f"{url} não existe (404): confira o nome da empresa no config.yaml")
            if response.status_code in (429, 503, 502, 500, 504):
                last_error = f"HTTP {response.status_code}"
                if wait is None:
                    break
                retry = response.headers.get("retry-after", "")
                self._sleep(float(retry) if retry.isdigit() else wait)
                continue
            raise SourceError(f"{url} respondeu HTTP {response.status_code}")
        raise SourceError(f"{url} não respondeu: {last_error}")


class JobSource:
    """Uma fonte de vagas. `search` devolve vagas já no formato comum."""

    name = "base"
    # True: a própria API busca pelas palavras-chave (o filtro local pode olhar também a descrição).
    server_side_search = False
    # True: a fonte lista vagas de empresas configuradas (precisa de `companies`).
    needs_companies = False
    home = ""

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:  # pragma: no cover - interface
        raise NotImplementedError


# ---------------------------------------------------------------------------- ajudantes

_TAGS = re.compile(r"<[^>]+>")
_BLOCKS = re.compile(r"</?(p|div|br|li|ul|ol|h[1-6]|tr)[^>]*>", re.IGNORECASE)


def html_to_text(value: str | None) -> str:
    """HTML de descrição de vaga para texto simples legível."""
    if not value:
        return ""
    text = html.unescape(value)
    text = _BLOCKS.sub("\n", text)
    text = _TAGS.sub("", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def parse_date(value: Any) -> datetime | None:
    """Datas como as APIs mandam: ISO 8601, epoch em segundos ou milissegundos, 'AAAA-MM-DD'."""
    if value in (None, ""):
        return None
    try:
        if isinstance(value, (int, float)) or (isinstance(value, str) and value.isdigit()):
            number = float(value)
            if number > 1e12:
                number /= 1000
            return datetime.fromtimestamp(number, tz=UTC)
        text = str(value).strip().replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except (ValueError, OSError, OverflowError):
        pass
    for pattern in ("%a, %d %b %Y %H:%M:%S %z", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            parsed = datetime.strptime(str(value).strip(), pattern)
            return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            continue
    return None


def text_of(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        for key in ("name", "label", "text", "value"):
            if value.get(key):
                return str(value[key]).strip()
        return ""
    if isinstance(value, list):
        return ", ".join(part for part in (text_of(item) for item in value) if part)
    return str(value)


def looks_remote(*texts: str) -> bool:
    joined = " ".join(texts).lower()
    return any(word in joined for word in ("remote", "remoto", "home office", "anywhere", "teletrabalho", "100% remoto"))
