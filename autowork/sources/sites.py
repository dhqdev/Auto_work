"""Os sites de vagas que o Auto_work pesquisa pelo próprio navegador, como você faria: abre a busca,
lê os resultados, abre cada vaga nova e guarda a descrição.

Cada site é uma "receita": o endereço de busca, o formato dos links de vaga e onde fica o texto da
vaga. Você pode cadastrar outros sites em search.sites com label, search_url e link_pattern.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote_plus

from autowork.config import SiteSettings
from autowork.models import normalize


@dataclass(frozen=True)
class SitePreset:
    name: str
    label: str
    # Onde fazer login (botão "Conectar conta" no painel).
    home: str
    # {keywords}, {location} (codificados para URL), {keywords_slug}, {location_slug}, {location_suffix}, {easy_apply}
    search_url: str
    # Regex aplicado ao link absoluto; o primeiro grupo que casar é o id da vaga.
    link_pattern: str = ""
    # Endereço canônico da vaga a partir do id (vazio = o próprio link).
    canonical: str = ""
    requires_login: bool = False
    # Os termos de uso do site proíbem robôs: só roda com accept_terms_risk.
    restricted: bool = False
    default_location: str = ""
    description_selectors: tuple[str, ...] = ()
    company_selectors: tuple[str, ...] = ()
    location_selectors: tuple[str, ...] = ()
    # O site costuma pedir currículo por e-mail (a IA procura o endereço no texto da vaga).
    email_applications: bool = False
    notes: str = ""
    custom: bool = False
    tags: tuple[str, ...] = field(default_factory=tuple)


PRESETS: dict[str, SitePreset] = {
    preset.name: preset
    for preset in (
        SitePreset(
            name="linkedin",
            label="LinkedIn",
            home="https://www.linkedin.com/login",
            search_url="https://www.linkedin.com/jobs/search/?keywords={keywords}&location={location}&f_TPR=r604800{easy_apply}",
            link_pattern=r"linkedin\.com/(?:comm/)?jobs/view/(?:[^/?#]*-)?(\d{6,})|[?&]currentJobId=(\d{6,})",
            canonical="https://www.linkedin.com/jobs/view/{id}/",
            requires_login=True,
            restricted=True,
            default_location="Brasil",
            description_selectors=(".jobs-description__content", "#job-details", ".show-more-less-html__markup", ".description__text"),
            company_selectors=(
                ".job-details-jobs-unified-top-card__company-name", ".jobs-unified-top-card__company-name",
                ".topcard__org-name-link", ".topcard__flavor",
            ),
            location_selectors=(
                ".job-details-jobs-unified-top-card__primary-description-container",
                ".jobs-unified-top-card__bullet", ".topcard__flavor--bullet",
            ),
            notes="Candidatura simplificada (Easy Apply) dentro do LinkedIn. Faça login no navegador do robô antes.",
            tags=("Login", "Easy Apply"),
        ),
        SitePreset(
            name="indeed",
            label="Indeed",
            home="https://br.indeed.com/account/login",
            search_url="https://br.indeed.com/jobs?q={keywords}&l={location}&fromage=14",
            link_pattern=r"[?&]jk=([0-9a-f]{16})",
            canonical="https://br.indeed.com/viewjob?jk={id}",
            requires_login=True,
            restricted=True,
            description_selectors=("#jobDescriptionText", ".jobsearch-JobComponent-description"),
            company_selectors=('[data-testid="inlineHeader-companyName"]', '[data-company-name="true"]', ".jobsearch-CompanyInfoContainer a"),
            location_selectors=('[data-testid="inlineHeader-companyLocation"]', '[data-testid="job-location"]', ".jobsearch-JobInfoHeader-subtitle div:last-child"),
            notes="Candidatura pelo Indeed (Smart Apply) ou no site da empresa. Faça login no navegador do robô antes.",
            tags=("Login",),
        ),
        SitePreset(
            name="empregacampinas",
            label="Emprega Campinas",
            home="https://empregacampinas.com.br/",
            search_url="https://empregacampinas.com.br/?s={keywords}",
            link_pattern=r"empregacampinas\.com\.br/([a-z0-9-]+-\d+-vagas?(?:-\d+)?)/?(?:[?#].*)?$",
            canonical="https://empregacampinas.com.br/{id}/",
            description_selectors=(".entry-content", ".post-content", "article", "main"),
            email_applications=True,
            notes="Vagas de Campinas e região. A maioria pede o currículo por e-mail: o robô envia pelo seu e-mail (SMTP).",
            tags=("Sem login", "Por e-mail"),
        ),
        SitePreset(
            name="vagascom",
            label="Vagas.com",
            home="https://www.vagas.com.br/login-candidatos",
            search_url="https://www.vagas.com.br/vagas-de-{keywords_slug}{location_suffix}",
            link_pattern=r"vagas\.com\.br/vagas/v(\d+)",
            canonical="https://www.vagas.com.br/vagas/v{id}",
            requires_login=True,
            description_selectors=(".job-description", ".job-tab-content", "#JobContent", "article"),
            company_selectors=(".job-shortdescription__company", "h2.job-shortdescription__company"),
            location_selectors=(".info-localizacao", ".job-breadcrumb__item--location"),
            notes="Precisa estar logado no Vagas.com para se candidatar.",
            tags=("Login",),
        ),
        SitePreset(
            name="infojobs",
            label="InfoJobs",
            home="https://www.infojobs.com.br/login.aspx",
            search_url="https://www.infojobs.com.br/empregos.aspx?palabra={keywords}",
            link_pattern=r"infojobs\.com\.br/vaga-de-[^?#]*?__(\d+)\.aspx",
            requires_login=True,
            restricted=True,
            description_selectors=("#VacancyDescription", ".js_vacancyDescription", "article"),
            notes="Precisa estar logado no InfoJobs.",
            tags=("Login",),
        ),
        SitePreset(
            name="catho",
            label="Catho",
            home="https://www.catho.com.br/signin/",
            search_url="https://www.catho.com.br/vagas/{keywords_slug}/",
            link_pattern=r"catho\.com\.br/vagas/[^/?#]+/(\d+)/",
            requires_login=True,
            restricted=True,
            description_selectors=('[data-testid="job-description"]', "article", "main"),
            notes="Precisa estar logado na Catho (alguns recursos são pagos).",
            tags=("Login",),
        ),
    )
}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", normalize(text)).strip("-")


def preset_for(name: str, settings: SiteSettings) -> SitePreset | None:
    """A receita do site: a pronta (com o que você mudou) ou a de um site seu."""
    base = PRESETS.get(name)
    if base is None:
        if not settings.search_url:
            return None
        return SitePreset(
            name=name,
            label=settings.label or name,
            home=settings.search_url.split("?")[0],
            search_url=settings.search_url,
            link_pattern=settings.link_pattern,
            requires_login=settings.requires_login,
            custom=True,
        )
    changes = {}
    if settings.search_url:
        changes["search_url"] = settings.search_url
    if settings.link_pattern:
        changes["link_pattern"] = settings.link_pattern
    if settings.label:
        changes["label"] = settings.label
    if not changes:
        return base
    from dataclasses import replace

    return replace(base, **changes)


def search_url(preset: SitePreset, keyword: str, location: str, settings: SiteSettings) -> str:
    location = location or preset.default_location
    values = {
        "keywords": quote_plus(keyword),
        "location": quote_plus(location),
        "keywords_slug": slug(keyword),
        "location_slug": slug(location),
        "location_suffix": f"-em-{slug(location)}" if location else "",
        "easy_apply": "&f_AL=true" if settings.easy_apply_only else "",
    }
    url = preset.search_url
    for key, value in values.items():
        url = url.replace("{" + key + "}", value)
    return url


def match_link(preset: SitePreset, href: str) -> tuple[str, str] | None:
    """(id, endereço da vaga) se o link é de uma vaga deste site."""
    if not preset.link_pattern:
        return None
    found = re.search(preset.link_pattern, href)
    if not found:
        return None
    job_id = next((group for group in found.groups() if group), None) or found.group(0)
    url = preset.canonical.format(id=job_id) if preset.canonical else href.split("#")[0]
    return job_id, url
