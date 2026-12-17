from datetime import UTC, datetime

import httpx

from autowork.config import SearchSettings, SourceSettings
from autowork.sources import Http, search_all
from autowork.sources.base import html_to_text, parse_date
from tests.fakes import json_transport

GUPY = {
    "data": [
        {
            "id": 123, "name": "Desenvolvedor Python Pleno", "careerPageName": "Empresa X",
            "description": "<p>Vaga para <b>Python</b> e Django.</p>", "type": "vacancy_type_effective",
            "publishedDate": "2026-12-10T12:00:00.000Z", "isRemoteWork": True, "city": "", "state": "",
            "country": "Brasil", "jobUrl": "https://empresax.gupy.io/jobs/123?jobBoardSource=gupy_public_page",
            "workplaceType": "remote", "disabilities": True,
        },
        {
            "id": 124, "name": "Analista de Dados", "careerPageName": "Empresa Y", "description": "", "type": "vacancy_legal_entity",
            "publishedDate": "2026-12-11T12:00:00.000Z", "isRemoteWork": False, "city": "São Paulo", "state": "São Paulo",
            "jobUrl": "https://empresay.gupy.io/jobs/124", "workplaceType": "hybrid",
        },
    ],
    "pagination": {"offset": 0, "limit": 50, "total": 2},
}
GREENHOUSE = {"jobs": [{"id": 9, "title": "Backend Engineer", "absolute_url": "https://boards.greenhouse.io/acme/jobs/9",
                        "location": {"name": "Remote - LATAM"}, "content": "&lt;p&gt;Python &amp;amp; Go&lt;/p&gt;",
                        "updated_at": "2026-12-01T10:00:00-05:00", "company_name": "Acme"}]}
LEVER = [{"id": "abc", "text": "Python Developer", "hostedUrl": "https://jobs.lever.co/beta/abc", "applyUrl": "https://jobs.lever.co/beta/abc/apply",
          "categories": {"location": "São Paulo", "commitment": "Full-time"}, "descriptionPlain": "Build APIs", "lists": [{"text": "Requirements", "content": "<li>Python</li>"}],
          "createdAt": 1765000000000, "workplaceType": "hybrid"}]
ASHBY = {"jobs": [{"id": "u1", "title": "Software Engineer", "jobUrl": "https://jobs.ashbyhq.com/gamma/u1", "applyUrl": "https://jobs.ashbyhq.com/gamma/u1/application",
                   "location": "Remote", "isRemote": True, "isListed": True, "descriptionPlain": "Python", "publishedAt": "2026-12-05T00:00:00Z"},
                  {"id": "u2", "title": "Hidden", "jobUrl": "https://jobs.ashbyhq.com/gamma/u2", "isListed": False}]}
REMOTIVE = {"jobs": [{"id": 77, "url": "https://remotive.com/remote-jobs/software-dev/python-77", "title": "Senior Python Engineer",
                      "company_name": "Delta", "candidate_required_location": "Americas", "description": "<p>Python</p>",
                      "publication_date": "2026-12-12T08:00:00", "job_type": "full_time", "salary": "$80k"}]}
REMOTEOK = [{"legal": "notice"}, {"id": "55", "position": "Python Dev", "company": "Eps", "url": "https://remoteok.com/remote-jobs/55", "apply_url": "https://eps.com/apply",
                                  "location": "Worldwide", "description": "py", "epoch": 1765400000, "salary_min": 50000, "salary_max": 90000}]


def settings(**sources) -> SearchSettings:
    return SearchSettings(keywords=["python"], sources={name: SourceSettings(**value) for name, value in sources.items()})


def http(routes) -> Http:
    return Http(cache_dir=None, requests_per_minute=10000, transport=json_transport(routes), sleep=lambda seconds: None)


def test_gupy_parses_and_paginates():
    report = search_all(settings(gupy={"enabled": True}), http({"portal.api.gupy.io/api/v1/jobs": GUPY}))
    assert report.errors == {}
    first, second = report.jobs
    assert first.id == "gupy:123"
    assert first.company == "Empresa X" and first.remote and first.location == "Remoto"
    assert first.description == "Vaga para Python e Django."
    assert first.employment_type == "CLT (efetivo)"
    assert first.posted_at == datetime(2026, 12, 10, 12, tzinfo=UTC)
    assert second.location == "São Paulo, São Paulo (híbrido)" and second.employment_type == "PJ"


def test_company_boards():
    routes = {
        "boards-api.greenhouse.io/v1/boards/acme/jobs": GREENHOUSE,
        "api.lever.co/v0/postings/beta": LEVER,
        "api.ashbyhq.com/posting-api/job-board/gamma": ASHBY,
    }
    report = search_all(
        settings(gupy={"enabled": False}, remotive={"enabled": False}, greenhouse={"enabled": True, "companies": ["acme"]},
                 lever={"enabled": True, "companies": ["beta"]}, ashby={"enabled": True, "companies": ["gamma"]}),
        http(routes),
    )
    assert report.errors == {}
    by_source = {job.source: job for job in report.jobs}
    assert by_source["greenhouse"].description == "Python & Go"
    assert by_source["greenhouse"].remote
    assert by_source["lever"].apply_url.endswith("/apply")
    assert "Requirements" in by_source["lever"].description
    assert [job.title for job in report.jobs if job.source == "ashby"] == ["Software Engineer"]


def test_remote_boards_and_errors_do_not_stop_search():
    routes = {"remotive.com/api/remote-jobs": REMOTIVE, "remoteok.com/api": REMOTEOK}
    report = search_all(
        settings(gupy={"enabled": True}, remotive={"enabled": True}, remoteok={"enabled": True}, lever={"enabled": True}), http(routes)
    )
    assert "gupy" in report.errors  # 404 no dublê
    assert "lever" in report.errors  # ativado sem empresas
    titles = {job.title for job in report.jobs}
    assert titles == {"Senior Python Engineer", "Python Dev"}
    remoteok = next(job for job in report.jobs if job.source == "remoteok")
    assert remoteok.apply_url == "https://eps.com/apply" and remoteok.region == "Worldwide"


def test_http_cache_and_retry(tmp_path):
    calls = []

    def handler(request):
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json={"ok": True})

    client = Http(cache_dir=tmp_path, requests_per_minute=10000, transport=httpx.MockTransport(handler), sleep=lambda seconds: None)
    assert client.get_json("https://example.com/api") == {"ok": True}
    assert client.get_json("https://example.com/api") == {"ok": True}
    assert len(calls) == 2  # um 429 e um 200; a segunda leitura veio do cache


def test_helpers():
    assert html_to_text("<p>Olá&nbsp;<b>mundo</b></p><ul><li>a</li><li>b</li></ul>") == "Olá mundo\n\na\n\nb"
    assert parse_date(1765000000000).year == 2025
    assert parse_date("2026-12-01").tzinfo is not None
    assert parse_date("lixo") is None
