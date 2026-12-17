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
SMTP_PASSWORD_ENV = "AUTOWORK_SMTP_PASSWORD"
CHROMIUM_ENV = "AUTOWORK_CHROMIUM_PATH"
HOME_ENV = "AUTOWORK_HOME"
OPENROUTER_URL = "https://openrouter.ai/api/v1"

# Sites cujos termos de uso proíbem robôs. O Auto_work só busca e se candidata neles se você ativar o site
# em search.sites E marcar accept_terms_risk: true (você assume o risco de a conta ser limitada pelo site).
# Sem isso, vagas desses sites são descartadas e nunca recebem candidatura automática.
TERMS_RESTRICTED = {
    "linkedin.com": "linkedin",
    "indeed.com": "indeed",
    "glassdoor.com": "glassdoor",
    "glassdoor.com.br": "glassdoor",
    "catho.com.br": "catho",
    "infojobs.com.br": "infojobs",
}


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


class SiteSettings(BaseModel):
    """Um site de vagas pesquisado pelo navegador do robô (LinkedIn, Indeed, Emprega Campinas...)."""

    enabled: bool = False
    # Obrigatório nos sites cujos termos proíbem robôs (LinkedIn, Indeed, Catho, InfoJobs).
    accept_terms_risk: bool = False
    # Quantas vagas novas abrir por rodada neste site (cada uma é uma página visitada).
    max_results: int = 25
    # Só no LinkedIn: buscar apenas vagas com "Candidatura simplificada" (o robô consegue concluir).
    easy_apply_only: bool = True
    # Sites próprios: nome, endereço de busca com {keywords} e {location}, e (opcional) um regex dos links de vaga.
    label: str = ""
    search_url: str = ""
    link_pattern: str = ""
    requires_login: bool = False


def _default_sites() -> dict[str, SiteSettings]:
    return {
        name: SiteSettings()
        for name in ("linkedin", "indeed", "empregacampinas", "vagascom", "infojobs", "catho")
    }


class MonitorSettings(BaseModel):
    """O robô de plantão: de tempos em tempos busca, avalia e (se você quiser) se candidata sozinho."""

    enabled: bool = False
    interval_minutes: int = 180
    # Só roda dentro deste horário (hora local, 0-24).
    active_hours: tuple[int, int] = (8, 22)
    search: bool = True
    score: bool = True
    # Candidata-se às vagas aprovadas a cada rodada (respeitando apply.mode e os limites diários).
    apply: bool = False
    # No modo review, quanto tempo esperar sua confirmação no painel antes de deixar a vaga para depois.
    confirm_timeout_minutes: int = 30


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
    sites: dict[str, SiteSettings] = Field(default_factory=_default_sites)
    # Pausa (segundos) entre páginas abertas nos sites pesquisados pelo navegador.
    site_delay_s: tuple[float, float] = (2.5, 6.0)


def allowed_restricted_hosts(search: "SearchSettings") -> set[str]:
    """Os sites restritos que você liberou (accept_terms_risk) para busca e candidatura."""
    accepted = {name for name, site in search.sites.items() if site.accept_terms_risk}
    return {host for host, name in TERMS_RESTRICTED.items() if name in accepted}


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
    """Seu e-mail. IMAP (somente leitura) pega códigos de verificação; SMTP envia candidaturas para vagas
    que pedem "mande o currículo para rh@empresa" (comum no Emprega Campinas). Ambos opcionais."""

    imap_host: str = ""
    imap_port: int = 993
    address: str = ""
    folder: str = "INBOX"
    smtp_host: str = ""
    smtp_port: int = 587
    # Nome que aparece como remetente (vazio = o nome do perfil).
    sender_name: str = ""
    # Candidatar-se por e-mail quando a vaga só aceita assim.
    apply_by_email: bool = True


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
    monitor: MonitorSettings = Field(default_factory=MonitorSettings)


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
    def uploads_dir(self) -> Path:
        path = self.data_dir / "uploads"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def env_file(self) -> Path:
        return self.root / ".env"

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
        return _environment_overrides(Settings())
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
    sites = _default_sites()
    for name, value in ((raw.get("search") or {}).get("sites") or {}).items():
        try:
            sites[name] = SiteSettings.model_validate(value or {})
        except ValidationError as error:
            raise ConfigError(f"Site '{name}' inválido em {path.name}: {error}") from error
    raw.setdefault("search", {})
    raw["search"] = {**(raw["search"] or {}), "sources": sources, "sites": sites}
    try:
        settings = Settings.model_validate(raw)
    except ValidationError as error:
        raise ConfigError(f"{path.name} tem um valor inválido:\n{error}") from error
    return _environment_overrides(settings)


def _environment_overrides(settings: Settings) -> Settings:
    # No Docker não há tela: o navegador roda sempre sem janela.
    if os.environ.get("AUTOWORK_HEADLESS", "").strip() in ("1", "true", "yes"):
        settings.apply.headless = True
    return settings


CONFIG_HEADER = (
    "# Configuração do Auto_work (também editável pelo painel: autowork painel).\n"
    "# Segredos (chave da OpenRouter, senhas de e-mail) ficam no .env, nunca aqui.\n"
)


def save_settings(path: Path, settings: Settings) -> Path:
    data = settings.model_dump(mode="json")
    path.write_text(CONFIG_HEADER + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")
    return path


SECRET_NAMES = {"openrouter_api_key": KEY_ENV, "imap_password": IMAP_PASSWORD_ENV, "smtp_password": SMTP_PASSWORD_ENV}


def save_secrets(env_file: Path, values: dict[str, str]) -> None:
    """Grava segredos no .env (e no ambiente deste processo). Valor vazio apaga. Nunca vão para o Git."""
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []
    for name, value in values.items():
        variable = SECRET_NAMES[name]
        value = value.strip().replace("\n", "")
        lines = [line for line in lines if not line.strip().startswith(f"{variable}=")]
        if value:
            lines.append(f"{variable}={value}")
            os.environ[variable] = value
        else:
            os.environ.pop(variable, None)
    env_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
    try:
        env_file.chmod(0o600)
    except OSError:
        pass


def secrets_status() -> dict[str, bool]:
    return {name: bool(os.environ.get(variable, "").strip()) for name, variable in SECRET_NAMES.items()}


def smtp_password() -> str:
    return os.environ.get(SMTP_PASSWORD_ENV, "").strip() or imap_password()


def api_key() -> str:
    return os.environ.get(KEY_ENV, "").strip()


def imap_password() -> str:
    return os.environ.get(IMAP_PASSWORD_ENV, "").strip()


def chromium_path(settings: Settings) -> str:
    return settings.browser.executable_path or os.environ.get(CHROMIUM_ENV, "").strip()
