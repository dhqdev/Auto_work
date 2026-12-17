"""A API do painel (FastAPI) e o front-end React já compilado (autowork/web/dist).

Segurança: o painel escuta só em 127.0.0.1. Toda chamada que muda algo precisa do cabeçalho
X-Autowork (outro site aberto no seu navegador não consegue mandá-lo), e o cabeçalho Host precisa
ser local (protege contra "DNS rebinding"). Segredos nunca voltam nas respostas.
"""

from __future__ import annotations

import os
import shutil
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from fastapi import Body, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ValidationError

from autowork import __version__
from autowork.config import (
    ConfigError,
    Settings,
    TERMS_RESTRICTED,
    Workspace,
    api_key,
    save_secrets,
    save_settings,
    secrets_status,
)
from autowork.db import STATUS_LABELS, StoredJob
from autowork.models import Job, Profile
from autowork.service import Service

HERE = Path(__file__).parent
DIST = Path(os.environ.get("AUTOWORK_FRONTEND_DIST") or HERE / "dist")
LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]", "testserver"}
JOB_FILTERS = {
    "fila": ("approved",),
    "avaliadas": ("scored",),
    "novas": ("new",),
    "enviadas": ("submitted", "unconfirmed"),
    "problemas": ("blocked", "failed"),
    "teste": ("dry_run",),
    "descartadas": ("filtered", "skipped", "closed"),
    "ativas": ("new", "scored", "approved", "applying", "submitted", "unconfirmed", "blocked", "failed", "dry_run"),
}


def allowed_hosts() -> set[str]:
    extra = {host.strip().lower() for host in os.environ.get("AUTOWORK_ALLOWED_HOSTS", "").split(",") if host.strip()}
    return LOCAL_HOSTS | extra


def job_summary(stored: StoredJob) -> dict[str, Any]:
    job = stored.job
    return {
        "id": stored.id, "source": job.source, "title": job.title, "company": job.company, "location": job.location,
        "remote": job.remote, "region": job.region, "url": job.url, "apply_url": job.apply_url, "salary": job.salary,
        "employment_type": job.employment_type, "posted_at": job.posted_at.isoformat() if job.posted_at else None,
        "found_at": stored.found_at, "status": stored.status, "status_label": STATUS_LABELS.get(stored.status, stored.status),
        "status_reason": stored.status_reason, "score": stored.score, "verdict": (stored.score_details or {}).get("verdict", ""),
        "site": job.extra.get("site", ""), "apply_email": job.extra.get("apply_email", ""),
    }


class StatusChange(BaseModel):
    ids: list[str]
    status: str


class ManualJob(BaseModel):
    url: str
    title: str = ""
    company: str = ""
    description: str = ""


class AnswerIn(BaseModel):
    question: str = ""
    answer: str


class TaskIn(BaseModel):
    kind: str
    params: dict[str, Any] = {}


def create_app(workspace: Workspace, service: Service | None = None, start_service: bool = True) -> FastAPI:
    service = service or Service(workspace)
    tracker = service.tracker

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if start_service:
            service.start()
        try:
            yield
        finally:
            service.stop()

    app = FastAPI(title="Auto_work", version=__version__, docs_url="/api/docs", redoc_url=None,
                  openapi_url="/api/openapi.json", lifespan=lifespan)
    app.state.service = service

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = (request.headers.get("host") or "").lower()
        hostname = urlsplit(f"//{host}").hostname or ""
        if hostname not in allowed_hosts() and f"[{hostname}]" not in allowed_hosts():
            return JSONResponse({"detail": "Host não permitido. Abra o painel por http://127.0.0.1."}, status_code=403)
        if request.method not in ("GET", "HEAD", "OPTIONS") and request.url.path.startswith("/api/"):
            if request.headers.get("x-autowork") != "1":
                return JSONResponse({"detail": "Cabeçalho X-Autowork ausente."}, status_code=403)
        return await call_next(request)

    def bad(message: str, code: int = 400) -> HTTPException:
        return HTTPException(code, message)

    # ------------------------------------------------------------------ visão geral

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        settings = _settings()
        profile = service.profile()
        counts = tracker.counts()
        current = service.current
        return {
            "version": __version__,
            "workspace": str(workspace.root),
            "counts": counts,
            "labels": STATUS_LABELS,
            "total_jobs": sum(counts.values()),
            "sent_today": tracker.sent_today(),
            "max_per_day": settings.apply.max_applications_per_day,
            "total_cost": round(tracker.total_cost(), 4),
            "session_cost": round(service.session_cost, 4),
            "has_key": bool(api_key()),
            "has_profile": profile is not None,
            "profile_name": profile.name if profile else "",
            "keywords": settings.search.keywords,
            "mode": settings.apply.mode,
            "sources_enabled": [name for name, source in settings.search.sources.items() if source.enabled],
            "sites_enabled": [name for name, site in settings.search.sites.items() if site.enabled],
            "monitor": service.monitor_state(),
            "current": current.public() if current else None,
            "prompts": len(service.pending_prompts()),
            "busy": service.busy(),
        }

    @app.get("/api/stats")
    def stats(days: int = 30) -> dict[str, Any]:
        applications = tracker.applications(limit=2000)
        by_status: dict[str, int] = {}
        for application in applications:
            by_status[application["status"]] = by_status.get(application["status"], 0) + 1
        return {"daily": tracker.daily(max(7, min(days, 120))), "sources": tracker.sources(), "applications": by_status}

    # ------------------------------------------------------------------ perfil

    @app.get("/api/profile")
    def get_profile() -> dict[str, Any]:
        from autowork.cli import profile_warnings
        from autowork.profile import load_profile

        try:
            profile = load_profile(workspace)
            exists = True
        except ConfigError:
            profile, exists = Profile(), False
        return {"profile": profile.model_dump(), "exists": exists, "warnings": profile_warnings(profile) if exists else [],
                "years_of_experience": profile.years_of_experience()}

    @app.put("/api/profile")
    def put_profile(data: dict[str, Any] = Body(...)) -> dict[str, Any]:
        from autowork.profile import save_profile

        try:
            profile = Profile.model_validate(data.get("profile", data))
        except ValidationError as error:
            raise bad(f"Perfil inválido: {error.errors()[0].get('loc')} {error.errors()[0].get('msg')}") from error
        save_profile(workspace, profile)
        return get_profile()

    @app.post("/api/profile/import")
    def import_resume(file: UploadFile = File(...)) -> dict[str, Any]:
        """Lê o currículo com IA e devolve o perfil preenchido para você revisar (ainda não salva)."""
        from autowork.profile import extract_profile, load_profile, merge_profiles, read_resume_text

        suffix = Path(file.filename or "curriculo.pdf").suffix.lower()
        if suffix not in (".pdf", ".docx", ".txt", ".md"):
            raise bad("Envie o currículo em PDF, DOCX ou TXT.")
        target = workspace.uploads_dir / f"curriculo-{datetime.now().strftime('%Y%m%d-%H%M%S')}{suffix}"
        with target.open("wb") as handle:
            shutil.copyfileobj(file.file, handle, length=1024 * 1024)
        if target.stat().st_size > 15 * 1024 * 1024:
            target.unlink(missing_ok=True)
            raise bad("Arquivo grande demais (máximo 15 MB).")
        try:
            text = read_resume_text(target)
            settings = _settings()
            llm = service._llm(settings)
            extracted = extract_profile(llm, settings.llm.fast_model, text)
        except ConfigError as error:
            raise bad(str(error)) from error
        profile = extracted.profile
        try:
            profile = merge_profiles(load_profile(workspace), profile)
        except ConfigError:
            pass
        service.session_cost += llm.usage.cost
        return {
            "profile": profile.model_dump(),
            "suggested_keywords": extracted.suggested_keywords,
            "suggested_locations": extracted.suggested_locations,
            "characters": len(text),
            "cost": round(llm.usage.cost, 5),
            "file": target.name,
        }

    # ------------------------------------------------------------------ configurações e segredos

    def _settings() -> Settings:
        try:
            return workspace.settings()
        except ConfigError as error:
            raise bad(str(error)) from error

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        from autowork.sources.sites import PRESETS

        settings = _settings()
        sites = []
        for name, site in settings.search.sites.items():
            preset = PRESETS.get(name)
            sites.append({
                "name": name,
                "label": site.label or (preset.label if preset else name),
                "builtin": preset is not None,
                "restricted": bool(preset and preset.restricted),
                "requires_login": bool(preset.requires_login if preset else site.requires_login),
                "home": preset.home if preset else (site.search_url.split("?")[0] if site.search_url else ""),
                "notes": preset.notes if preset else "Site cadastrado por você.",
                "tags": list(preset.tags) if preset else ["Seu site"],
                "connected_at": tracker.get_value(f"connected:{name}") or "",
            })
        return {
            "settings": settings.model_dump(mode="json"),
            "secrets": secrets_status(),
            "sites": sites,
            "restricted_hosts": sorted(TERMS_RESTRICTED),
        }

    @app.put("/api/settings")
    def put_settings(data: dict[str, Any] = Body(...)) -> dict[str, Any]:
        try:
            settings = Settings.model_validate(data.get("settings", data))
        except ValidationError as error:
            first = error.errors()[0]
            raise bad(f"Configuração inválida em {'.'.join(str(part) for part in first.get('loc', []))}: {first.get('msg')}") from error
        save_settings(workspace.config_file, settings)
        from autowork.pipeline import refilter

        refilter(settings, tracker, service.profile())
        return get_settings()

    @app.put("/api/secrets")
    def put_secrets(data: dict[str, str] = Body(...)) -> dict[str, bool]:
        values = {name: value for name, value in data.items() if name in ("openrouter_api_key", "imap_password", "smtp_password")}
        if not values:
            raise bad("Nada para salvar.")
        save_secrets(workspace.env_file, values)
        return secrets_status()

    @app.post("/api/llm/test")
    def test_llm() -> dict[str, Any]:
        from autowork.llm import LLMError

        settings = _settings()
        try:
            llm = service._llm(settings)
            llm.chat(settings.llm.fast_model, [{"role": "user", "content": "Responda só: ok"}], max_tokens=5)
        except (ConfigError, LLMError) as error:
            return {"ok": False, "message": str(error)}
        return {"ok": True, "message": f"OpenRouter respondeu ({settings.llm.fast_model}). Custo: US$ {llm.usage.cost:.5f}"}

    # ------------------------------------------------------------------ vagas

    @app.get("/api/jobs")
    def list_jobs(filtro: str = "ativas", q: str = "", source: str = "", min_score: int | None = None,
                  limit: int = 50, offset: int = 0, order: str = "score") -> dict[str, Any]:
        statuses = JOB_FILTERS.get(filtro) if filtro != "todas" else None
        rows, total = tracker.search_jobs(statuses, q.strip(), source, min_score, max(1, min(limit, 200)), max(0, offset), order)
        counts = tracker.counts()
        tabs = {name: sum(counts.get(status, 0) for status in statuses) for name, statuses in JOB_FILTERS.items()}
        tabs["todas"] = sum(counts.values())
        return {"jobs": [job_summary(row) for row in rows], "total": total, "tabs": tabs, "sources": tracker.sources()}

    @app.get("/api/job")
    def job_detail(id: str) -> dict[str, Any]:  # noqa: A002 - nome do parâmetro na URL
        job_id = id
        from autowork.documents.generate import existing_documents

        stored = tracker.get(job_id)
        if stored is None:
            raise bad("Vaga não encontrada.", 404)
        applications = tracker.applications(job_id)
        for application in applications:
            application["fields"] = tracker.application_fields(application["id"])
        documents = existing_documents(workspace, stored.job)
        return {
            **job_summary(stored),
            "description": stored.job.description,
            "score_details": stored.score_details,
            "notes": stored.notes,
            "applications": applications,
            "documents": {
                "resume": str(documents.resume_pdf) if documents else "",
                "cover_letter": str(documents.cover_letter_pdf or "") if documents else "",
                "cover_letter_text": documents.cover_letter_text if documents else "",
            },
            "events": tracker.events(job_id),
        }

    @app.post("/api/jobs/status")
    def change_status(change: StatusChange) -> dict[str, int]:
        reasons = {"approved": "aprovada por você", "skipped": "ignorada por você", "scored": "voltou para avaliadas", "new": "voltou para novas"}
        if change.status not in reasons:
            raise bad("Status inválido.")
        changed = 0
        for job_id in change.ids:
            if tracker.get(job_id):
                tracker.set_status(job_id, change.status, reasons[change.status])
                changed += 1
        return {"changed": changed}

    @app.post("/api/jobs/notes")
    def set_notes(data: dict[str, str] = Body(...)) -> dict[str, bool]:
        tracker.set_notes(data.get("id", ""), data.get("notes", ""))
        return {"ok": True}

    @app.post("/api/jobs/manual")
    def add_manual(data: ManualJob) -> dict[str, Any]:
        from autowork.config import allowed_restricted_hosts
        from autowork.filters import blocked_host

        url = data.url.strip()
        if not url.startswith(("http://", "https://")):
            raise bad("Cole o link completo da vaga (começando com https://).")
        if blocked := blocked_host(url, allowed_restricted_hosts(_settings().search)):
            raise bad(f"{blocked} proíbe robôs nos termos de uso. Libere o site em Fontes (por sua conta e risco) ou candidate-se por lá.")
        job = Job(source="manual", external_id="", title=data.title or "Vaga", company=data.company or (urlsplit(url).hostname or ""),
                  url=url, description=data.description)
        tracker.upsert_job(job)
        tracker.set_status(job.id, "approved", "adicionada por você")
        return {"id": job.id}

    # ------------------------------------------------------------------ candidaturas, respostas, arquivos

    @app.get("/api/applications")
    def applications(limit: int = 200) -> list[dict[str, Any]]:
        rows = tracker.applications(limit=max(1, min(limit, 1000)))
        for row in rows:
            row["status_label"] = STATUS_LABELS.get(row["status"], row["status"])
            row["fields"] = tracker.application_fields(row["id"])
        return rows

    @app.get("/api/answers")
    def answers() -> list[dict[str, Any]]:
        return tracker.answers()

    @app.post("/api/answers")
    def add_answer(data: AnswerIn) -> dict[str, bool]:
        if not data.question.strip() or not data.answer.strip():
            raise bad("Escreva a pergunta e a resposta.")
        tracker.set_answer(data.question.strip(), data.answer.strip(), source="user")
        return {"ok": True}

    @app.put("/api/answers")
    def review_answer(data: dict[str, str] = Body(...)) -> dict[str, bool]:
        tracker.review_answer(data.get("key", ""), data.get("answer") or None)
        return {"ok": True}

    @app.delete("/api/answers")
    def delete_answer(key: str) -> dict[str, bool]:
        tracker.delete_answer(key)
        return {"ok": True}

    @app.get("/api/accounts")
    def accounts() -> list[dict[str, Any]]:
        return tracker.accounts()

    @app.get("/api/file")
    def file(path: str) -> FileResponse:
        target = Path(path).resolve()
        root = workspace.data_dir.resolve()
        if root not in target.parents or not target.is_file():
            raise bad("Arquivo não encontrado.", 404)
        return FileResponse(target)

    # ------------------------------------------------------------------ robô: tarefas, perguntas, monitor

    @app.post("/api/tasks")
    def new_task(task: TaskIn) -> dict[str, Any]:
        try:
            run = service.submit(task.kind, task.params)
        except ValueError as error:
            raise bad(str(error)) from error
        return run.public(0)

    @app.get("/api/tasks")
    def tasks() -> list[dict[str, Any]]:
        return service.list_runs()

    @app.get("/api/tasks/{run_id}")
    def task(run_id: str, since: int = 0) -> dict[str, Any]:
        found = service.get_run(run_id, since)
        if found is None:
            raise bad("Tarefa não encontrada.", 404)
        return found

    @app.post("/api/tasks/{run_id}/cancel")
    def cancel(run_id: str) -> dict[str, bool]:
        return {"ok": service.cancel(run_id)}

    @app.get("/api/prompts")
    def prompts() -> list[dict[str, Any]]:
        return service.pending_prompts()

    @app.post("/api/prompts/{prompt_id}")
    def answer(prompt_id: str, data: dict[str, bool] = Body(...)) -> dict[str, bool]:
        return {"ok": service.answer(prompt_id, bool(data.get("answer")))}

    @app.get("/api/monitor")
    def monitor() -> dict[str, Any]:
        return service.monitor_state()

    @app.put("/api/monitor")
    def set_monitor(data: dict[str, Any] = Body(...)) -> dict[str, Any]:
        settings = _settings()
        merged = {**settings.monitor.model_dump(), **{key: value for key, value in data.items() if key in type(settings.monitor).model_fields}}
        try:
            settings.monitor = type(settings.monitor).model_validate(merged)
        except ValidationError as error:
            raise bad(f"Monitor inválido: {error.errors()[0].get('msg')}") from error
        save_settings(workspace.config_file, settings)
        return service.monitor_state()

    # ------------------------------------------------------------------ o front-end

    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=str(DIST / "assets")), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            raise bad("Não encontrado.", 404)
        candidate = (DIST / path).resolve() if path else None
        if candidate and DIST.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
        index = DIST / "index.html"
        if index.is_file():
            return FileResponse(index)
        return HTMLResponse(
            "<h1>Auto_work</h1><p>O front-end ainda não foi compilado. Rode <code>./install.sh</code> "
            "(ou <code>cd frontend && npm install && npm run build</code>). A API está em <a href='/api/docs'>/api/docs</a>.</p>",
            status_code=200,
        )

    return app
