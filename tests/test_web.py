"""A API do painel e o robô por trás dela (fila de tarefas, perguntas para você, monitor)."""

from __future__ import annotations

import threading
import time

import pytest
from fastapi.testclient import TestClient

from autowork.config import KEY_ENV, Settings, Workspace, save_settings
from autowork.db import Tracker
from autowork.llm import Usage
from autowork.models import Job
from autowork.service import Service

HEADERS = {"X-Autowork": "1"}


class FakeLLM:
    """Responde o esquema pedido com um valor fixo (para importar currículo sem rede)."""

    def __init__(self, answer: dict) -> None:
        self.answer = answer
        self.usage = Usage()
        self.budget = None

    def json(self, model, system, user, schema, name="resposta"):
        self.usage.cost += 0.002
        return schema.model_validate(self.answer)


@pytest.fixture()
def workspace(tmp_path, monkeypatch):
    monkeypatch.delenv(KEY_ENV, raising=False)
    return Workspace(tmp_path)


def wait_for(predicate, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("tempo esgotado")


def test_api_guards_host_and_header(workspace):
    client = TestClient(_app(workspace))
    assert client.get("/api/status").status_code == 200
    assert client.post("/api/answers", json={"question": "a", "answer": "b"}).status_code == 403
    assert client.get("/api/status", headers={"Host": "evil.example.com"}).status_code == 403
    assert client.get("/api/file", params={"path": "/etc/passwd"}).status_code == 404
    page = client.get("/vagas")
    assert page.status_code == 200 and "Auto_work" in page.text


def test_profile_settings_secrets_and_jobs(workspace, monkeypatch):
    client = TestClient(_app(workspace))
    status = client.get("/api/status").json()
    assert status["has_profile"] is False and status["has_key"] is False

    empty = client.get("/api/profile").json()
    assert empty["exists"] is False
    profile = empty["profile"]
    profile["personal"]["full_name"] = "Maria da Silva"
    profile["personal"]["email"] = "maria@example.com"
    profile["skills"] = ["Python", "Django"]
    saved = client.put("/api/profile", json={"profile": profile}, headers=HEADERS).json()
    assert saved["exists"] and saved["profile"]["skills"] == ["Python", "Django"]
    assert client.put("/api/profile", json={"profile": {"experience": [{"title": "sem empresa"}]}}, headers=HEADERS).status_code == 400

    settings = client.get("/api/settings").json()
    assert {site["name"] for site in settings["sites"]} >= {"linkedin", "indeed", "empregacampinas"}
    assert settings["secrets"] == {"openrouter_api_key": False, "imap_password": False, "smtp_password": False}
    data = settings["settings"]
    data["search"]["keywords"] = ["desenvolvedor python"]
    data["search"]["sites"]["meu-site"] = {"enabled": True, "label": "Meu site", "search_url": "https://x.example/busca?q={keywords}"}
    data["monitor"]["enabled"] = True
    updated = client.put("/api/settings", json={"settings": data}, headers=HEADERS).json()
    assert updated["settings"]["search"]["keywords"] == ["desenvolvedor python"]
    assert any(site["name"] == "meu-site" and not site["builtin"] for site in updated["sites"])
    assert workspace.settings().monitor.enabled
    assert client.put("/api/settings", json={"settings": {"apply": {"mode": "turbo"}}}, headers=HEADERS).status_code == 400

    monkeypatch.setenv(KEY_ENV, "")
    secrets = client.put("/api/secrets", json={"openrouter_api_key": "sk-or-v1-teste"}, headers=HEADERS).json()
    assert secrets["openrouter_api_key"] is True
    assert "sk-or-v1-teste" in workspace.env_file.read_text()
    assert "sk-or-v1-teste" not in client.get("/api/settings").text
    client.put("/api/secrets", json={"openrouter_api_key": ""}, headers=HEADERS)
    assert "OPENROUTER_API_KEY" not in workspace.env_file.read_text()

    tracker = Tracker(workspace.db_file)
    job = Job(source="gupy", external_id="7", title="Desenvolvedor Python", company="Firma", url="https://firma.gupy.io/jobs/7", description="Python")
    tracker.upsert_job(job)
    tracker.set_score(job.id, 90, {"reasons": ["combina"], "verdict": "aplicar"})
    tracker.set_status(job.id, "scored")
    listing = client.get("/api/jobs", params={"filtro": "avaliadas"}).json()
    assert listing["total"] == 1 and listing["jobs"][0]["score"] == 90 and listing["tabs"]["avaliadas"] == 1
    assert client.get("/api/jobs", params={"q": "nada-disso"}).json()["total"] == 0
    detail = client.get("/api/job", params={"id": job.id}).json()
    assert detail["score_details"]["reasons"] == ["combina"] and detail["applications"] == []
    assert client.post("/api/jobs/status", json={"ids": [job.id], "status": "approved"}, headers=HEADERS).json() == {"changed": 1}
    assert client.post("/api/jobs/status", json={"ids": [job.id], "status": "submitted"}, headers=HEADERS).status_code == 400
    assert Tracker(workspace.db_file).get(job.id).status == "approved"

    blocked = client.post("/api/jobs/manual", json={"url": "https://www.linkedin.com/jobs/view/123/"}, headers=HEADERS)
    assert blocked.status_code == 400 and "linkedin" in blocked.json()["detail"]
    added = client.post("/api/jobs/manual", json={"url": "https://empresa.gupy.io/jobs/5", "title": "Dev"}, headers=HEADERS).json()
    assert Tracker(workspace.db_file).get(added["id"]).status == "approved"

    assert client.post("/api/answers", json={"question": "Tem CNH?", "answer": "Sim, B"}, headers=HEADERS).json() == {"ok": True}
    answers = client.get("/api/answers").json()
    key = answers[0]["key"]
    client.put("/api/answers", json={"key": key, "answer": "Sim, categoria B"}, headers=HEADERS)
    assert client.get("/api/answers").json()[0]["answer"] == "Sim, categoria B"
    client.delete("/api/answers", params={"key": key}, headers=HEADERS)
    assert client.get("/api/answers").json() == []
    stats = client.get("/api/stats").json()
    assert len(stats["daily"]) == 30 and stats["sources"]["gupy"] == 1


def test_resume_import_fills_profile(workspace):
    answer = {
        "profile": {"personal": {"full_name": "João Souza", "email": "joao@example.com"}, "headline": "Analista de Dados",
                    "skills": ["SQL", "Python"], "experience": [{"company": "Aurora", "title": "Analista"}]},
        "suggested_keywords": ["analista de dados"],
        "suggested_locations": ["Campinas"],
    }
    service = Service(workspace, llm_factory=lambda settings: FakeLLM(answer))
    client = TestClient(_app(workspace, service))
    resume = ("João Souza - Analista de Dados\njoao@example.com\nExperiência: Aurora, Analista, SQL e Python.\n" * 3).encode()
    result = client.post("/api/profile/import", files={"file": ("curriculo.txt", resume, "text/plain")}, headers=HEADERS).json()
    assert result["profile"]["personal"]["full_name"] == "João Souza"
    assert result["suggested_keywords"] == ["analista de dados"] and result["cost"] > 0
    assert not workspace.profile_file.exists()  # só salva quando você confere
    bad = client.post("/api/profile/import", files={"file": ("foto.png", b"x", "image/png")}, headers=HEADERS)
    assert bad.status_code == 400


def test_service_runs_tasks_prompts_and_monitor(workspace):
    settings = Settings()
    settings.matching.use_llm = False
    settings.monitor.enabled = True
    save_settings(workspace.config_file, settings)
    from autowork.profile import save_profile
    from autowork.models import Profile

    save_profile(workspace, Profile.model_validate({"personal": {"full_name": "Maria"}, "skills": ["Python"]}))
    tracker = Tracker(workspace.db_file)
    tracker.upsert_job(Job(source="gupy", external_id="1", title="Dev Python", company="A", url="https://a.gupy.io/jobs/1", description="Python e Django"))
    service = Service(workspace, llm_factory=lambda settings: None)
    service.handlers["cycle"] = lambda run: {"ok": True}
    client = TestClient(_app(workspace, service, start=True))
    with client:
        run = client.post("/api/tasks", json={"kind": "score"}, headers=HEADERS).json()
        wait_for(lambda: client.get(f"/api/tasks/{run['id']}").json()["status"] == "done")
        detail = client.get(f"/api/tasks/{run['id']}", params={"since": 0}).json()
        assert detail["result"]["scored"] == 1 and any("avaliadas" in line for line in detail["lines"])
        assert Tracker(workspace.db_file).get("gupy:1").score is not None
        assert client.post("/api/tasks", json={"kind": "nada"}, headers=HEADERS).status_code == 400

        answers: list = []
        thread = threading.Thread(target=lambda: answers.append(service.ask("confirm", "Enviar?", "resumo", timeout_s=10)))
        thread.start()
        wait_for(lambda: client.get("/api/prompts").json())
        prompt = client.get("/api/prompts").json()[0]
        assert prompt["title"] == "Enviar?" and client.get("/api/status").json()["prompts"] == 1
        client.post(f"/api/prompts/{prompt['id']}", json={"answer": True}, headers=HEADERS)
        thread.join(5)
        assert answers == [True] and client.get("/api/prompts").json() == []
        assert service.ask("human", "x", "y", timeout_s=0.2) is None

        cycle = service.monitor_tick()
        assert cycle is not None and cycle.origin == "monitor"
        wait_for(lambda: client.get(f"/api/tasks/{cycle.id}").json()["status"] == "done")
        assert service.monitor_tick() is None  # a próxima rodada só depois do intervalo
        state = client.get("/api/monitor").json()
        assert state["enabled"] and state["last_run"]
        client.put("/api/monitor", json={"enabled": False}, headers=HEADERS)
        assert client.get("/api/monitor").json()["enabled"] is False
        apply_run = client.post("/api/tasks", json={"kind": "apply"}, headers=HEADERS).json()
        wait_for(lambda: client.get(f"/api/tasks/{apply_run['id']}").json()["status"] in ("failed", "done"))
        assert "OpenRouter" in client.get(f"/api/tasks/{apply_run['id']}").json()["error"]


def _app(workspace: Workspace, service: Service | None = None, start: bool = False):
    from autowork.web.app import create_app

    return create_app(workspace, service=service, start_service=start)
