"""Busca pelo navegador em sites de vagas (páginas locais imitando um site) e candidatura por e-mail."""

from __future__ import annotations

import pytest

from autowork.apply.browser import BrowserSession
from autowork.apply.runner import Applier
from autowork.config import Settings, SiteSettings, Workspace, allowed_restricted_hosts
from autowork.db import Tracker
from autowork.filters import blocked_host, judge
from autowork.models import Job
from autowork.sources.browser_search import BrowserSearch, SiteBlocked, _email_in
from autowork.sources.sites import PRESETS, match_link, preset_for, search_url
from tests.test_browser import PROFILE, SilentUI, settings as apply_settings


def site_settings(base: str, pattern: str = r"/sites/vaga-(\d+)\.html") -> Settings:
    value = Settings()
    value.search.keywords = ["desenvolvedor python"]
    value.search.locations = []
    value.search.site_delay_s = (0, 0)
    value.search.sites = {
        "teste": SiteSettings(enabled=True, label="Site Teste", search_url=f"{base}/sites/busca.html?q={{keywords}}", link_pattern=pattern, max_results=5),
    }
    return value


def test_presets_build_search_urls_and_match_links():
    linkedin = PRESETS["linkedin"]
    url = search_url(linkedin, "desenvolvedor python", "Campinas", SiteSettings(easy_apply_only=True))
    assert "keywords=desenvolvedor+python" in url and "location=Campinas" in url and "f_AL=true" in url
    assert match_link(linkedin, "https://www.linkedin.com/jobs/view/dev-python-at-x-3812345678?trk=a") == (
        "3812345678", "https://www.linkedin.com/jobs/view/3812345678/")
    assert match_link(linkedin, "https://www.linkedin.com/jobs/search/?currentJobId=3999999999")[0] == "3999999999"
    indeed = PRESETS["indeed"]
    assert match_link(indeed, "https://br.indeed.com/rc/clk?jk=0123456789abcdef&from=serp") == (
        "0123456789abcdef", "https://br.indeed.com/viewjob?jk=0123456789abcdef")
    campinas = PRESETS["empregacampinas"]
    assert match_link(campinas, "https://empregacampinas.com.br/professor-de-ingles-campinas-2-vagas-197/")[0] == "professor-de-ingles-campinas-2-vagas-197"
    assert match_link(campinas, "https://empregacampinas.com.br/categoria/vaga/") is None
    vagas = PRESETS["vagascom"]
    assert search_url(vagas, "Analista de Dados", "São Paulo", SiteSettings()) == "https://www.vagas.com.br/vagas-de-analista-de-dados-em-sao-paulo"
    assert match_link(vagas, "https://www.vagas.com.br/vagas/v2654321/analista")[0] == "2654321"
    custom = preset_for("meu", SiteSettings(search_url="https://x.example/busca?q={keywords}", label="Meu site"))
    assert custom is not None and custom.custom and custom.label == "Meu site"
    assert preset_for("meu", SiteSettings()) is None


def test_restricted_sites_need_explicit_acceptance():
    search = Settings().search
    job = Job(source="linkedin", external_id="1", title="Desenvolvedor Python", company="X", url="https://www.linkedin.com/jobs/view/1/")
    assert blocked_host(job.url, allowed_restricted_hosts(search)) == "linkedin.com"
    assert not judge(job, search).keep
    search.keywords = ["desenvolvedor python"]
    search.sites["linkedin"].accept_terms_risk = True
    assert blocked_host(job.url, allowed_restricted_hosts(search)) == ""
    assert judge(job, search).keep
    assert blocked_host("https://br.indeed.com/viewjob?jk=1", allowed_restricted_hosts(search)) == "indeed.com"


def test_email_detection_needs_context():
    assert _email_in("Interessados enviar currículo para vagas@empresa.com.br até sexta.") == "vagas@empresa.com.br"
    assert _email_in("Dúvidas sobre o site: contato@portal.com") == ""


@pytest.mark.browser
def test_browser_search_reads_results_and_job_pages(tmp_path, form_server, chromium_path):
    value = site_settings(form_server)
    lines: list[str] = []
    with BrowserSession(tmp_path / "perfil", headless=True, executable_path=chromium_path) as browser:
        report = BrowserSearch(browser, value.search, log=lines.append, sleep=lambda seconds: None).run()
    assert report.errors == {}
    assert report.per_site == {"teste": 2}
    jobs = {job.external_id: job for job in report.jobs}
    first = jobs["101"]
    assert first.title == "Desenvolvedor Python Pleno"
    assert first.company == "Nimbus Tecnologia" and first.location == "Campinas, SP"
    assert "FastAPI" in first.description
    assert first.extra["apply_email"] == "rh@nimbus.example.com"
    assert first.url.endswith("/sites/vaga-101.html?ref=busca")
    second = jobs["102"]
    assert second.remote and "apply_email" not in second.extra


@pytest.mark.browser
def test_browser_search_skips_known_jobs_and_reports_login_walls(tmp_path, form_server, chromium_path):
    value = site_settings(form_server)
    with BrowserSession(tmp_path / "perfil", headless=True, executable_path=chromium_path) as browser:
        report = BrowserSearch(browser, value.search, known=lambda job_id: job_id == "teste:101", sleep=lambda seconds: None).run()
        assert [job.external_id for job in report.jobs] == ["102"]
        value.search.sites["teste"].search_url = f"{form_server}/sites/login.html?q={{keywords}}"
        report = BrowserSearch(browser, value.search, sleep=lambda seconds: None).run()
        assert "login" in report.errors["teste"].lower()
        asked: list[str] = []
        report = BrowserSearch(browser, value.search, ask_human=lambda reason: asked.append(reason) or False, sleep=lambda seconds: None).run()
        assert asked and "teste" in report.errors
    restricted = Settings().search
    restricted.keywords = ["python"]
    restricted.sites["linkedin"].enabled = True
    report = BrowserSearch(None, restricted).run()
    assert "termos de uso" in report.errors["linkedin"]
    with pytest.raises(SiteBlocked):
        raise SiteBlocked("x")


@pytest.mark.browser
def test_run_search_stores_site_jobs(tmp_path, form_server, chromium_path):
    from autowork.pipeline import run_search
    from autowork.sources import Http

    workspace = Workspace(tmp_path)
    value = site_settings(form_server)
    for source in value.search.sources.values():
        source.enabled = False
    value.browser.executable_path = chromium_path
    value.apply.headless = True
    tracker = Tracker(workspace.db_file)
    stats = run_search(workspace, value, tracker, None, log=lambda line: None, http=Http(), sleep=lambda seconds: None)
    assert stats.new == 2 and stats.kept == 2 and stats.per_source["teste"] == 2
    stored = tracker.get("teste:101")
    assert stored.job.extra["apply_email"] == "rh@nimbus.example.com"


@pytest.mark.browser
def test_email_application(tmp_path, chromium_path, monkeypatch):
    from autowork.apply import email_apply

    sent: list = []
    monkeypatch.setattr(email_apply, "send", lambda settings, password, message, timeout=60.0: sent.append(message))
    monkeypatch.setenv("AUTOWORK_SMTP_PASSWORD", "senha-de-teste")
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    value = apply_settings(chromium_path, mode="review")
    value.email.address = "maria@example.com"
    value.email.smtp_host = "smtp.example.com"
    job = Job(source="teste", external_id="101", title="Desenvolvedor Python", company="Nimbus", url="http://127.0.0.1:9/vaga",
              description="Envie o currículo para rh@nimbus.example.com", extra={"apply_email": "rh@nimbus.example.com", "email_subject": "DEV PYTHON", "browser_site": "teste"})
    tracker.upsert_job(job)
    ui = SilentUI(confirm=True)
    applier = Applier(workspace, value, PROFILE, tracker, _NoLLM(), ui, browser=None, hints=[], liveness=lambda url: False)
    outcome = applier.apply(tracker.get(job.id))
    assert outcome.status == "submitted", outcome
    assert sent and sent[0]["To"] == "rh@nimbus.example.com" and sent[0]["Subject"] == "DEV PYTHON"
    attachments = [part.get_filename() for part in sent[0].iter_attachments()]
    assert attachments and attachments[0].endswith(".pdf")
    assert any(field["question"] == "E-mail: para" for field in ui.confirmed_fields)
    assert tracker.get(job.id).status == "submitted"
    assert (workspace.applications_dir / "1.eml").is_file()

    # Sem SMTP: fica bloqueada com o rascunho salvo, para você enviar.
    monkeypatch.delenv("AUTOWORK_SMTP_PASSWORD")
    monkeypatch.delenv("AUTOWORK_IMAP_PASSWORD", raising=False)
    other = Job(source="teste", external_id="102", title="Desenvolvedor Python Jr", company="Cais", url="http://127.0.0.1:9/vaga2",
                extra={"apply_email": "vagas@cais.example.com"})
    tracker.upsert_job(other)
    outcome = applier.apply(tracker.get(other.id))
    assert outcome.status == "blocked" and outcome.reason == "no_smtp"
    assert len(sent) == 1


class _NoLLM:
    """Sem IA: o e-mail sai do modelo simples."""

    from autowork.llm import Usage as _Usage

    def __init__(self) -> None:
        self.usage = self._Usage()
        self.budget = None

    def json(self, *args, **kwargs):
        from autowork.llm import LLMError

        raise LLMError("sem IA no teste")

    def chat(self, *args, **kwargs):
        from autowork.llm import LLMError

        raise LLMError("sem IA no teste")
