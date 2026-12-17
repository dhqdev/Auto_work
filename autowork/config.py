"""Configuração do Auto_work.

Tudo o que é ajustável fica em `config.yaml` na pasta de trabalho (por padrão a pasta atual, ou a
variável AUTOWORK_HOME). Segredos (chave da OpenRouter, senha do e-mail) ficam no `.env` ou no
ambiente, nunca no YAML e nunca no Git.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, ValidationError

CONFIG_FILE = "config.yaml"
PROFILE_FILE = "profile.yaml"
KEY_ENV = "OPENROUTER_API_KEY"
IMAP_PASSWORD_ENV = "AUTOWORK_IMAP_PASSWORD"
CHROMIUM_ENV = "AUTOWORK_CHROMIUM_PATH"
HOME_ENV = "AUTOWORK_HOME"
OPENROUTER_URL = "https://openrouter.ai/api/v1"

# Sites cujos termos de uso proíbem automação de candidaturas: o robô nunca se candidata por eles.
BLOCKED_HOSTS = ("linkedin.com", "indeed.com", "glassdoor.com", "glassdoor.com.br", "catho.com.br", "infojobs.com.br")


class ConfigError(Exception):
    """Configuração ausente ou inválida, explicada em palavras simples."""


class LLMSettings(BaseModel):
    base_url: str = OPENROUTER_URL
    # Preenche os formulários (precisa de "tool calling").
    agent_model: str = "deepseek/deepseek-v4.1-flash"
    # Escreve currículo e carta de apresentação.
    writer_model: str = "anthropic/claude-haiku-5.5"
    # Chamadas curtas: avaliar vagas, ler o currículo, conferir se a candidatura foi enviada.
    fast_model: str = "deepseek/deepseek-v4.1-flash"
    temperature: float = 0.2
    timeout_s: float = 120.0
    app_title: str = "Auto_work"
    # Teto de gasto por candidatura, em dólares (o custo vem da própria OpenRouter).
    max_cost_per_application_usd: float = 0.50


class SourceSettings(BaseModel):
    enabled: bool = False
    # Para fontes por empresa (Greenhouse, Lever, Ashby...): os identificadores das empresas.
    companies: list[str] = Field(default_factory=list)
    # Parâmetros extras da fonte (ex.: jobicy geo=brazil).
    options: dict[str, str] = Field(default_factory=dict)


def _default_sources() -> dict[str, SourceSettings]:
    return {
        "gupy": SourceSettings(enabled=True),
        "remotive": SourceSettings(enabled=True),
        "himalayas": SourceSettings(enabled=False),
        "jobicy": SourceSettings(enabled=False),
        "arbeitnow": SourceSettings(enabled=False),
        "remoteok": SourceSettings(enabled=False),
        "greenhouse": SourceSettings(enabled=False),
        "lever": SourceSettings(enabled=False),
        "ashby": SourceSettings(enabled=False),
        "workable": SourceSettings(enabled=False),
        "smartrecruiters": SourceSettings(enabled=False),
        "recruitee": SourceSettings(enabled=False),
    }


class SearchSettings(BaseModel):
    keywords: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    remote_only: bool = False
    accept_remote: bool = True
    max_age_days: int = 21
    exclude_keywords: list[str] = Field(default_factory=list)
    exclude_companies: list[str] = Field(default_factory=list)
    max_results_per_source: int = 100
    # Educação com as APIs públicas: no máximo tantas requisições por minuto em cada site.
    requests_per_minute: int = 30
    cache_minutes: int = 60
    sources: dict[str, SourceSettings] = Field(default_factory=_default_sources)


class MatchingSettings(BaseModel):
    use_llm: bool = True
    min_score: int = 65
    max_jobs_to_score: int = 60
    batch_size: int = 6
    # Aprova sozinho as vagas com nota >= min_score (senão você aprova com "autowork revisar" ou no painel).
    auto_approve: bool = False


class DocumentSettings(BaseModel):
    tailor_resume: bool = True
    cover_letter: bool = True
    # auto: no idioma da vaga; pt ou en para forçar.
    language: Literal["auto", "pt", "en"] = "auto"


class ApplySettings(BaseModel):
    # review: preenche tudo e pergunta antes de enviar; auto: envia sozinho; dry_run: nunca envia.
    mode: Literal["review", "auto", "dry_run"] = "review"
    max_applications_per_run: int = 10
    max_applications_per_day: int = 30
    delay_between_applications_s: tuple[int, int] = (45, 120)
    max_steps: int = 90
    headless: bool = False
    allow_account_creation: bool = True
    # Se ninguém estiver olhando (modo auto sem terminal), pausas para captcha/login viram "bloqueado".
    interactive: bool = True


class EmailSettings(BaseModel):
    """Leitura (somente leitura) do seu e-mail para pegar códigos de verificação. Opcional."""

    imap_host: str = ""
    imap_port: int = 993
    address: str = ""
    folder: str = "INBOX"


class BrowserSettings(BaseModel):
    executable_path: str = ""
    profile_dir: str = "data/browser-profile"
    slow_mo_ms: int = 0


class Settings(BaseModel):
    llm: LLMSettings = Field(default_factory=LLMSettings)
    search: SearchSettings = Field(default_factory=SearchSettings)
    matching: MatchingSettings = Field(default_factory=MatchingSettings)
    documents: DocumentSettings = Field(default_factory=DocumentSettings)
    apply: ApplySettings = Field(default_factory=ApplySettings)
    email: EmailSettings = Field(default_factory=EmailSettings)
    browser: BrowserSettings = Field(default_factory=BrowserSettings)


class Workspace:
    """A pasta onde ficam config.yaml, profile.yaml, .env e data/."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or Path(os.environ.get(HOME_ENV) or Path.cwd())).expanduser().resolve()
        load_dotenv(self.root / ".env", override=False)

    @property
    def config_file(self) -> Path:
        return self.root / CONFIG_FILE

    @property
    def profile_file(self) -> Path:
        return self.root / PROFILE_FILE

    @property
    def data_dir(self) -> Path:
        path = self.root / "data"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def db_file(self) -> Path:
        return self.data_dir / "autowork.db"

    @property
    def documents_dir(self) -> Path:
        path = self.data_dir / "documentos"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def applications_dir(self) -> Path:
        path = self.data_dir / "candidaturas"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def cache_dir(self) -> Path:
        path = self.data_dir / "cache"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def settings(self) -> Settings:
        return load_settings(self.config_file)

    def browser_profile(self, settings: Settings) -> Path:
        path = Path(settings.browser.profile_dir)
        return path if path.is_absolute() else self.root / path


def load_settings(path: Path) -> Settings:
    if not path.is_file():
        return Settings()
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8-sig")) or {}
    except yaml.YAMLError as error:
        raise ConfigError(f"{path.name} não é um YAML válido: {error}") from error
    if not isinstance(raw, dict):
        raise ConfigError(f"{path.name} precisa ser um mapa de chaves (chave: valor).")
    # Fontes: o que o usuário escreveu se soma aos padrões, em vez de apagá-los.
    sources = _default_sources()
    for name, value in ((raw.get("search") or {}).get("sources") or {}).items():
        try:
            sources[name] = SourceSettings.model_validate(value or {})
        except ValidationError as error:
            raise ConfigError(f"Fonte '{name}' inválida em {path.name}: {error}") from error
    raw.setdefault("search", {})
    raw["search"] = {**(raw["search"] or {}), "sources": sources}
    try:
        return Settings.model_validate(raw)
    except ValidationError as error:
        raise ConfigError(f"{path.name} tem um valor inválido:\n{error}") from error


def api_key() -> str:
    return os.environ.get(KEY_ENV, "").strip()


def imap_password() -> str:
    return os.environ.get(IMAP_PASSWORD_ENV, "").strip()


def chromium_path(settings: Settings) -> str:
    return settings.browser.executable_path or os.environ.get(CHROMIUM_ENV, "").strip()
