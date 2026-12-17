"""Partes sem navegador: agente (com página falsa), conferência do envio, e-mail, vaga encerrada,
nota das vagas, adaptação do currículo e o painel web."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from autowork.apply.agent import FormAgent
from autowork.apply.liveness import is_closed
from autowork.apply.mail import find_code, find_link
from autowork.apply.verify import classify
from autowork.config import Settings, Workspace
from autowork.db import Tracker
from autowork.documents.tailor import ResumeExperience, TailoredResume, detect_language, guard_resume
from autowork.llm import Usage
from autowork.matching import JobScore, ScoreBatch
from autowork.models import Job, Profile
from autowork.pipeline import run_scoring, run_search
from autowork.sources import Http
from tests.fakes import json_transport, tool_call


class FakeDriver:
    def __init__(self) -> None:
        self.snapshot = None
        self.calls: list[tuple[str, dict]] = []

    def run(self, name, arguments):
        self.calls.append((name, arguments))
        return "nada mudou"

    def locate(self, ref):
        if ref != "e9":
            raise ValueError("não existe")
        return object()


class ScriptLLM:
    def __init__(self, replies) -> None:
        self.replies = list(replies)
        self.usage = Usage()
        self.budget = None
        self.seen: list[list[dict]] = []

    def chat(self, model, messages, tools=None, **_):
        self.seen.append([dict(message) for message in messages])
        return self.replies.pop(0) if self.replies else tool_call("read_page", {}, 99)

    def json(self, model, system, user, schema, name=""):
        return self.replies.pop(0)


def finish(**values):
    base = {"status": "ready", "submit_ref": "e9", "summary": "ok", "blocked_reason": "none", "missing_field": ""}
    base.update(values)
    return tool_call("finish", base, 1)


def test_agent_stops_when_going_in_circles():
    llm = ScriptLLM([tool_call("click", {"ref": "e1"}, index) for index in range(10)])
    result = FormAgent(llm, "m", FakeDriver()).run("preencha")
    assert result.status == "blocked" and result.reason == "stuck"
    warnings = [m for m in llm.seen[-1] if m["role"] == "user" and "repetiu" in m["content"]]
    assert warnings, "a IA deveria ser avisada antes de parar"


def test_agent_validates_finish():
    llm = ScriptLLM([finish(submit_ref=""), finish(submit_ref="e5"), finish(submit_ref="e9")])
    result = FormAgent(llm, "m", FakeDriver()).run("preencha")
    assert result.status == "ready" and result.submit_ref == "e9"
    tool_answers = [m["content"] for m in llm.seen[-1] if m["role"] == "tool"]
    assert any("informe submit_ref" in answer for answer in tool_answers)
    assert any("Não achei e5" in answer for answer in tool_answers)


def test_agent_reports_blocked_reason():
    llm = ScriptLLM([finish(status="blocked", submit_ref="", blocked_reason="captcha", summary="hCaptcha")])
    result = FormAgent(llm, "m", FakeDriver()).run("preencha")
    assert (result.status, result.reason) == ("blocked", "captcha")


def test_agent_idle_and_max_steps():
    idle = ScriptLLM([{"role": "assistant", "content": "pensando"}] * 3)
    assert FormAgent(idle, "m", FakeDriver()).run("x").reason == "stuck"
    busy = ScriptLLM([tool_call("scroll", {"direction": "down", "ref": f"e{i}"}, i) for i in range(5)])
    assert FormAgent(busy, "m", FakeDriver(), max_steps=3).run("x").reason == "stuck"


def test_verify_uses_page_words_not_button_names():
    before = {"url": "https://x.com/apply", "text": "Form"}
    assert classify(None, "m", before, {"url": "https://x.com/apply", "text": "Obrigado por se candidatar! Sua candidatura foi recebida."}, []).outcome == "submitted"
    assert classify(None, "m", before, before, ["Email is required"]).outcome == "rejected"
    assert classify(None, "m", before, {"url": "https://x.com/thanks", "text": "..."}, []).outcome == "submitted"
    assert classify(None, "m", before, {"url": "https://x.com/apply", "text": "Form, Submit"}, []).outcome == "unknown"


def test_mail_code_extraction():
    assert find_code("Seu código de verificação é 482913. Ele expira em 10 minutos.") == "482913"
    assert find_code("Use the verification code: AB12CD to continue") == "AB12CD"
    assert find_code("Olá! 123456 é o seu acesso") == "123456"
    assert find_code("Pedido 2026/12/17") == ""
    assert find_link("Clique: https://empresa.gupy.io/confirm?token=abc para confirmar") == "https://empresa.gupy.io/confirm?token=abc"


def test_liveness():
    def handler(request):
        if request.url.path == "/gone":
            return httpx.Response(404)
        if request.url.path == "/closed":
            return httpx.Response(200, text="<h1>Esta vaga foi encerrada</h1>")
        return httpx.Response(200, text="<h1>Desenvolvedor</h1><button>Candidatar-se</button>")

    transport = httpx.MockTransport(handler)
    assert is_closed("https://x.gupy.io/gone", transport)
    assert is_closed("https://x.gupy.io/closed", transport)
    assert not is_closed("https://x.gupy.io/open", transport)
    assert not is_closed("file:///tmp/x.html", transport)


PROFILE = Profile.model_validate({
    "personal": {"full_name": "Ana Souza", "email": "ana@example.com", "country": "Brasil"},
    "experience": [{"company": "Firma Real", "title": "Dev", "start": "2021-01", "highlights": ["APIs"]}],
    "education": [{"institution": "USP", "degree": "BSc"}],
    "skills": ["Python", "Django"],
})


def test_guard_resume_removes_inventions():
    resume = TailoredResume(
        skills=["Python", "Kubernetes"],
        experience=[ResumeExperience(company="Firma Real", title="Dev"), ResumeExperience(company="Google", title="Staff")],
    )
    guarded = guard_resume(resume, PROFILE)
    assert [item.company for item in guarded.experience] == ["Firma Real"]
    assert guarded.skills == ["Python"]


def test_detect_language():
    assert detect_language("We are looking for a developer with experience and knowledge of the team work") == "en"
    assert detect_language("Buscamos uma pessoa desenvolvedora com experiência e conhecimento para a vaga") == "pt"


def test_search_filter_and_score_pipeline(tmp_path):
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    settings = Settings()
    settings.search.keywords = ["python"]
    settings.search.exclude_keywords = ["estágio"]
    settings.search.sources = {name: source for name, source in settings.search.sources.items() if name == "gupy"}
    data = {"data": [
        {"id": 1, "name": "Desenvolvedor Python", "careerPageName": "A", "jobUrl": "https://a.gupy.io/jobs/1", "isRemoteWork": True, "description": "Python"},
        {"id": 2, "name": "Estágio Python", "careerPageName": "B", "jobUrl": "https://b.gupy.io/jobs/2", "isRemoteWork": True},
    ], "pagination": {"total": 2}}
    http = Http(None, requests_per_minute=10000, transport=json_transport({"portal.api.gupy.io": data}), sleep=lambda s: None)
    stats = run_search(workspace, settings, tracker, PROFILE, log=lambda line: None, http=http)
    assert (stats.found, stats.new, stats.kept, stats.filtered) == (2, 2, 1, 1)
    settings.matching.auto_approve = True
    llm = ScriptLLM([ScoreBatch(scores=[JobScore(index=0, score=88, verdict="aplicar", reasons=["Python"], missing=[], language="pt")])])
    assert run_scoring(settings, tracker, PROFILE, llm, log=lambda line: None) == 1
    approved = tracker.jobs(("approved",))
    assert [stored.job.title for stored in approved] == ["Desenvolvedor Python"] and approved[0].score == 88


def test_web_panel(tmp_path):
    from autowork.web.app import create_app

    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    job = Job(source="gupy", external_id="7", title="Dev Python", company="Firma", url="https://firma.gupy.io/jobs/7", description="Python")
    tracker.upsert_job(job)
    tracker.set_score(job.id, 90, {"reasons": ["combina"], "verdict": "aplicar"})
    tracker.set_status(job.id, "scored")
    client = TestClient(create_app(workspace))
    page = client.get("/")
    assert page.status_code == 200 and "Dev Python" in page.text
    detail = client.get("/vaga/gupy:7")
    assert detail.status_code == 200 and "combina" in detail.text
    assert client.post("/vaga/gupy:7/status", data={"status": "approved", "token": "errado"}).status_code == 403
    token = page.text.split('name="token" value="')[1].split('"')[0]
    response = client.post("/vaga/gupy:7/status", data={"status": "approved", "token": token}, follow_redirects=False)
    assert response.status_code == 303
    assert Tracker(workspace.db_file).get(job.id).status == "approved"
    assert client.get("/arquivo", params={"path": "/etc/passwd"}).status_code == 404
    assert client.get("/respostas").status_code == 200
    assert client.get("/candidaturas").status_code == 200


def test_cli_iniciar_and_add(tmp_path, monkeypatch):
    from autowork import cli

    monkeypatch.setenv("AUTOWORK_HOME", str(tmp_path))
    monkeypatch.setattr(cli, "state", cli.State())
    runner = CliRunner()
    result = runner.invoke(cli.app, ["iniciar"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "config.yaml").is_file() and (tmp_path / "profile.yaml").is_file() and (tmp_path / ".env").is_file()
    assert cli.state.workspace.settings().search.keywords  # o exemplo é válido
    result = runner.invoke(cli.app, ["adicionar", "https://www.linkedin.com/jobs/view/1"])
    assert result.exit_code == 1 and "linkedin" in result.output.lower()
    result = runner.invoke(cli.app, ["adicionar", "https://empresa.gupy.io/jobs/5", "--titulo", "Dev", "--empresa", "Empresa"])
    assert result.exit_code == 0, result.output
    assert cli.state.tracker.jobs(("approved",))[0].job.company == "Empresa"
    result = runner.invoke(cli.app, ["respostas", "adicionar", "Tem CNH?", "Sim, B"])
    assert result.exit_code == 0
    result = runner.invoke(cli.app, ["status"])
    assert result.exit_code == 0 and "aprovada" in result.output
