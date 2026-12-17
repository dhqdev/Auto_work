"""O painel web: vagas, notas, candidaturas, prints e o banco de respostas, no seu navegador.

Roda só em 127.0.0.1. Todo formulário leva um token gerado na abertura do painel, para que nenhum
outro site consiga mudar seus dados por trás.
"""

from __future__ import annotations

import secrets
from pathlib import Path
from urllib.parse import quote

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from autowork.config import Workspace
from autowork.db import STATUS_LABELS, Tracker

HERE = Path(__file__).parent
FILTERS = {
    "": ("Todas", None),
    "fila": ("Na fila", ("approved",)),
    "avaliadas": ("Avaliadas", ("scored",)),
    "novas": ("Novas", ("new",)),
    "enviadas": ("Enviadas", ("submitted", "unconfirmed")),
    "problemas": ("Com problema", ("blocked", "failed")),
    "teste": ("Testes", ("dry_run",)),
    "descartadas": ("Descartadas", ("filtered", "skipped", "closed")),
}


def create_app(workspace: Workspace) -> FastAPI:
    app = FastAPI(title="Auto_work", docs_url=None, redoc_url=None)
    tracker = Tracker(workspace.db_file)
    token = secrets.token_urlsafe(24)
    templates = Jinja2Templates(directory=str(HERE / "templates"))
    templates.env.globals.update(labels=STATUS_LABELS, token=token, quote=quote)
    app.mount("/static", StaticFiles(directory=str(HERE / "static")), name="static")

    def check(form_token: str) -> None:
        if not secrets.compare_digest(form_token or "", token):
            raise HTTPException(403, "Token inválido: recarregue a página.")

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, filtro: str = "", q: str = "") -> HTMLResponse:
        _, statuses = FILTERS.get(filtro, FILTERS[""])
        rows = tracker.jobs(statuses or ("new", "scored", "approved", "submitted", "unconfirmed", "blocked", "failed", "dry_run"), limit=500)
        if q:
            needle = q.lower()
            rows = [row for row in rows if needle in row.job.title.lower() or needle in row.job.company.lower()]
        counts = tracker.counts()
        return templates.TemplateResponse(request, "index.html", {
            "rows": rows, "filtro": filtro, "q": q, "filters": FILTERS, "counts": counts,
            "sent_today": tracker.sent_today(), "cost": tracker.total_cost(),
        })

    @app.get("/vaga/{job_id:path}", response_class=HTMLResponse)
    def job_page(request: Request, job_id: str) -> HTMLResponse:
        stored = tracker.get(job_id)
        if stored is None:
            raise HTTPException(404, "Vaga não encontrada")
        applications = tracker.applications(job_id)
        for application in applications:
            application["fields"] = tracker.application_fields(application["id"])
        from autowork.documents.generate import existing_documents

        documents = existing_documents(workspace, stored.job)
        return templates.TemplateResponse(request, "job.html", {
            "stored": stored, "applications": applications, "documents": documents, "events": tracker.events(job_id),
        })

    @app.post("/vaga/{job_id:path}/status")
    def set_status(job_id: str, status: str = Form(...), token: str = Form(...)) -> RedirectResponse:
        check(token)
        if status not in ("approved", "skipped", "scored"):
            raise HTTPException(400, "status inválido")
        reasons = {"approved": "aprovada por você (painel)", "skipped": "ignorada por você (painel)", "scored": ""}
        tracker.set_status(job_id, status, reasons[status])
        return RedirectResponse(f"/vaga/{quote(job_id)}", status_code=303)

    @app.post("/vaga/{job_id:path}/notas")
    def set_notes(job_id: str, notes: str = Form(""), token: str = Form(...)) -> RedirectResponse:
        check(token)
        tracker.set_notes(job_id, notes)
        return RedirectResponse(f"/vaga/{quote(job_id)}", status_code=303)

    @app.post("/lote")
    def bulk(request: Request, status: str = Form(...), token: str = Form(...), ids: list[str] = Form(default=[])) -> RedirectResponse:
        check(token)
        if status not in ("approved", "skipped"):
            raise HTTPException(400, "status inválido")
        for job_id in ids:
            tracker.set_status(job_id, status, "pelo painel")
        return RedirectResponse(request.headers.get("referer") or "/", status_code=303)

    @app.get("/candidaturas", response_class=HTMLResponse)
    def applications_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "applications.html", {"applications": tracker.applications(limit=500)})

    @app.get("/respostas", response_class=HTMLResponse)
    def answers_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "answers.html", {"answers": tracker.answers()})

    @app.post("/respostas")
    def answers_save(
        key: str = Form(""), question: str = Form(""), answer: str = Form(""), action: str = Form("salvar"), token: str = Form(...)
    ) -> RedirectResponse:
        check(token)
        if action == "apagar" and key:
            tracker.delete_answer(key)
        elif action == "nova" and question.strip() and answer.strip():
            tracker.set_answer(question.strip(), answer.strip(), source="user")
        elif key:
            tracker.review_answer(key, answer)
        return RedirectResponse("/respostas", status_code=303)

    @app.get("/arquivo")
    def file(path: str) -> FileResponse:
        target = Path(path).resolve()
        root = workspace.data_dir.resolve()
        if root not in target.parents or not target.is_file():
            raise HTTPException(404, "Arquivo não encontrado")
        return FileResponse(target)

    return app
