"""O robô por trás do painel: uma fila de tarefas (buscar, avaliar, candidatar, ciclo completo,
documentos, conectar conta) executadas uma por vez numa thread própria, o registro do que cada uma
está fazendo, as perguntas que o robô faz a você (confirmar envio, resolver um CAPTCHA) e o monitor
que roda o ciclo sozinho de tempos em tempos.
"""

from __future__ import annotations

import os
import queue
import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from autowork.config import ConfigError, Settings, Workspace, api_key
from autowork.db import Tracker
from autowork.llm import LLM
from autowork.models import Job, Profile

MAX_RUNS = 40
MAX_LINES = 2000
TASK_LABELS = {
    "search": "Buscar vagas",
    "score": "Avaliar vagas com IA",
    "apply": "Candidatar-se",
    "cycle": "Ciclo completo",
    "documents": "Gerar currículo e carta",
    "connect": "Conectar conta",
}


def stamp() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class TaskCancelled(Exception):
    pass


@dataclass
class TaskRun:
    id: str
    kind: str
    label: str
    params: dict[str, Any]
    origin: str = "painel"
    status: str = "queued"  # queued | running | done | failed | cancelled
    created_at: str = field(default_factory=stamp)
    started_at: str = ""
    finished_at: str = ""
    lines: list[str] = field(default_factory=list)
    first_line: int = 0
    result: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    cancel: threading.Event = field(default_factory=threading.Event)

    def add(self, line: str) -> None:
        self.lines.append(f"{datetime.now().strftime('%H:%M:%S')}  {line}")
        if len(self.lines) > MAX_LINES:
            drop = len(self.lines) - MAX_LINES
            del self.lines[:drop]
            self.first_line += drop

    def public(self, since: int | None = None) -> dict[str, Any]:
        data = {
            "id": self.id, "kind": self.kind, "label": self.label, "params": self.params, "origin": self.origin,
            "status": self.status, "created_at": self.created_at, "started_at": self.started_at,
            "finished_at": self.finished_at, "result": self.result, "error": self.error,
            "line_count": self.first_line + len(self.lines),
        }
        if since is not None:
            start = max(0, since - self.first_line)
            data["lines"] = self.lines[start:]
            data["next"] = self.first_line + len(self.lines)
        else:
            data["last_line"] = self.lines[-1] if self.lines else ""
        return data


@dataclass
class Prompt:
    id: str
    kind: str  # human | confirm | connect
    title: str
    message: str
    run_id: str = ""
    job: dict[str, Any] | None = None
    fields: list[dict[str, str]] = field(default_factory=list)
    created_at: str = field(default_factory=stamp)
    expires_at: str = ""
    answer: bool | None = None
    event: threading.Event = field(default_factory=threading.Event)

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id, "kind": self.kind, "title": self.title, "message": self.message, "run_id": self.run_id,
            "job": self.job, "fields": self.fields, "created_at": self.created_at, "expires_at": self.expires_at,
        }


class WebUI:
    """Como a candidatura fala com você pelo painel (ApplyUI)."""

    def __init__(self, service: "Service", run: TaskRun, confirm_timeout_s: float) -> None:
        self.service = service
        self.run = run
        self.confirm_timeout_s = confirm_timeout_s
        self.unanswered: set[str] = set()
        self._job_id = ""

    def log(self, line: str) -> None:
        self.run.add(line)

    def ask_human(self, reason: str) -> bool:
        answer = self.service.ask("human", "O robô precisa de você", reason, self.run, timeout_s=max(self.confirm_timeout_s, 600))
        return bool(answer)

    def confirm_submit(self, job: Job, fields: list[dict[str, str]], summary: str) -> bool:
        answer = self.service.ask(
            "confirm", f"Enviar candidatura: {job.title}", summary, self.run,
            job={"id": job.id, "title": job.title, "company": job.company, "url": job.url},
            fields=fields, timeout_s=self.confirm_timeout_s,
        )
        if answer is None:
            self.unanswered.add(job.id)
            self.log("Sem resposta no painel: a vaga volta para a fila e fica para a próxima rodada.")
        return bool(answer)


class Service:
    def __init__(
        self,
        workspace: Workspace,
        llm_factory: Callable[[Settings], LLM | None] | None = None,
        sleep_check: float = 20.0,
    ) -> None:
        self.workspace = workspace
        self.tracker = Tracker(workspace.db_file)
        self.llm_factory = llm_factory or (lambda settings: LLM(settings.llm) if api_key() else None)
        self.sleep_check = sleep_check
        self.queue: queue.Queue[TaskRun] = queue.Queue()
        self.runs: OrderedDict[str, TaskRun] = OrderedDict()
        self.prompts: OrderedDict[str, Prompt] = OrderedDict()
        self.current: TaskRun | None = None
        self.lock = threading.RLock()
        self.shutdown_event = threading.Event()
        self.session_cost = 0.0
        self._threads: list[threading.Thread] = []
        self.handlers: dict[str, Callable[[TaskRun], dict[str, Any]]] = {
            "search": self._task_search,
            "score": self._task_score,
            "apply": self._task_apply,
            "cycle": self._task_cycle,
            "documents": self._task_documents,
            "connect": self._task_connect,
        }

    # ------------------------------------------------------------------ ciclo de vida

    def start(self, monitor: bool = True) -> None:
        worker = threading.Thread(target=self._worker, name="autowork-worker", daemon=True)
        worker.start()
        self._threads.append(worker)
        if monitor:
            watcher = threading.Thread(target=self._monitor_loop, name="autowork-monitor", daemon=True)
            watcher.start()
            self._threads.append(watcher)

    def stop(self) -> None:
        self.shutdown_event.set()
        with self.lock:
            for run in self.runs.values():
                run.cancel.set()
            for prompt in self.prompts.values():
                prompt.event.set()
        for thread in self._threads:
            thread.join(timeout=5)

    # ------------------------------------------------------------------ dados atuais

    def settings(self) -> Settings:
        return self.workspace.settings()

    def profile(self) -> Profile | None:
        from autowork.profile import load_profile

        try:
            return load_profile(self.workspace)
        except ConfigError:
            return None

    def _llm(self, settings: Settings, required: bool = True) -> LLM | None:
        llm = self.llm_factory(settings)
        if llm is None and required:
            raise ConfigError("Falta a chave da OpenRouter: coloque em Configurações → Inteligência artificial.")
        return llm

    # ------------------------------------------------------------------ fila

    def submit(self, kind: str, params: dict[str, Any] | None = None, origin: str = "painel") -> TaskRun:
        if kind not in self.handlers:
            raise ValueError(f"tarefa desconhecida: {kind}")
        params = params or {}
        with self.lock:
            if kind in ("search", "score", "cycle"):
                for run in self.runs.values():
                    if run.kind == kind and run.status in ("queued", "running"):
                        return run
            run = TaskRun(id=secrets.token_hex(6), kind=kind, label=TASK_LABELS[kind], params=params, origin=origin)
            self.runs[run.id] = run
            while len(self.runs) > MAX_RUNS:
                oldest = next(iter(self.runs))
                if self.runs[oldest].status in ("queued", "running"):
                    break
                self.runs.pop(oldest)
        self.queue.put(run)
        return run

    def cancel(self, run_id: str) -> bool:
        with self.lock:
            run = self.runs.get(run_id)
            if run is None or run.status not in ("queued", "running"):
                return False
            run.cancel.set()
            if run.status == "queued":
                run.status = "cancelled"
                run.finished_at = stamp()
            for prompt in list(self.prompts.values()):
                if prompt.run_id == run_id:
                    prompt.event.set()
        return True

    def list_runs(self) -> list[dict[str, Any]]:
        with self.lock:
            return [run.public() for run in reversed(self.runs.values())]

    def get_run(self, run_id: str, since: int = 0) -> dict[str, Any] | None:
        with self.lock:
            run = self.runs.get(run_id)
            return run.public(since) if run else None

    def busy(self) -> bool:
        with self.lock:
            return any(run.status in ("queued", "running") for run in self.runs.values())

    def _worker(self) -> None:
        while not self.shutdown_event.is_set():
            try:
                run = self.queue.get(timeout=0.5)
            except queue.Empty:
                continue
            if run.status == "cancelled":
                continue
            with self.lock:
                run.status = "running"
                run.started_at = stamp()
                self.current = run
            run.add(f"Começando: {run.label}")
            try:
                run.result = self.handlers[run.kind](run) or {}
                run.status = "cancelled" if run.cancel.is_set() else "done"
                run.add("Parado por você." if run.cancel.is_set() else "Concluído.")
            except TaskCancelled:
                run.status = "cancelled"
                run.add("Parado por você.")
            except Exception as error:  # noqa: BLE001 - a tarefa falha, o robô continua de pé
                run.status = "failed"
                run.error = str(error) or type(error).__name__
                run.add(f"Erro: {run.error}")
            finally:
                run.finished_at = stamp()
                with self.lock:
                    self.current = None
                try:
                    self.tracker.event(None, f"task:{run.kind}", f"{run.label}: {run.status}" + (f" — {run.error}" if run.error else ""))
                except Exception:  # noqa: BLE001
                    pass

    # ------------------------------------------------------------------ perguntas para você

    def ask(
        self,
        kind: str,
        title: str,
        message: str,
        run: TaskRun | None = None,
        job: dict[str, Any] | None = None,
        fields: list[dict[str, str]] | None = None,
        timeout_s: float = 3600,
    ) -> bool | None:
        """Mostra uma pergunta no painel e espera a resposta. None = ninguém respondeu a tempo."""
        prompt = Prompt(
            id=secrets.token_hex(6), kind=kind, title=title, message=message, run_id=run.id if run else "",
            job=job, fields=fields or [], expires_at=(datetime.now().astimezone() + timedelta(seconds=timeout_s)).isoformat(timespec="seconds"),
        )
        with self.lock:
            self.prompts[prompt.id] = prompt
        if run:
            run.add(f"Esperando você no painel: {title}")
        deadline = time.monotonic() + timeout_s
        try:
            while not prompt.event.is_set():
                if self.shutdown_event.is_set() or (run and run.cancel.is_set()):
                    return False
                if time.monotonic() >= deadline:
                    return None
                prompt.event.wait(0.5)
            return prompt.answer
        finally:
            with self.lock:
                self.prompts.pop(prompt.id, None)

    def answer(self, prompt_id: str, value: bool) -> bool:
        with self.lock:
            prompt = self.prompts.get(prompt_id)
            if prompt is None:
                return False
            prompt.answer = bool(value)
            prompt.event.set()
        return True

    def pending_prompts(self) -> list[dict[str, Any]]:
        with self.lock:
            return [prompt.public() for prompt in self.prompts.values()]

    # ------------------------------------------------------------------ as tarefas

    def _stopper(self, run: TaskRun) -> Callable[[], bool]:
        return lambda: run.cancel.is_set() or self.shutdown_event.is_set()

    def _sleeper(self, run: TaskRun) -> Callable[[float], None]:
        return lambda seconds: run.cancel.wait(seconds)

    def _track(self, llm: LLM | None, before: float) -> float:
        if llm is None:
            return 0.0
        spent = llm.usage.cost - before
        self.session_cost += spent
        return round(spent, 5)

    def _task_search(self, run: TaskRun, settings: Settings | None = None, browser=None) -> dict[str, Any]:
        from autowork.pipeline import run_search, sites_enabled

        settings = settings or self.settings()
        llm = self._llm(settings, required=False) if sites_enabled(settings) else None
        ui = WebUI(self, run, settings.monitor.confirm_timeout_minutes * 60)
        interactive = settings.apply.interactive and not settings.apply.headless
        stats = run_search(
            self.workspace, settings, self.tracker, self.profile(), log=run.add, llm=llm, browser=browser,
            ask_human=ui.ask_human if interactive else None, should_stop=self._stopper(run), sleep=self._sleeper(run),
        )
        run.add(f"{stats.found} encontradas · {stats.new} novas · {stats.kept} passaram no filtro · {stats.filtered} descartadas")
        for name, error in stats.errors.items():
            run.add(f"! {name}: {error}")
        return {"found": stats.found, "new": stats.new, "kept": stats.kept, "filtered": stats.filtered,
                "per_source": stats.per_source, "errors": stats.errors, "cost": self._track(llm, 0.0)}

    def _task_score(self, run: TaskRun, settings: Settings | None = None) -> dict[str, Any]:
        from autowork.pipeline import run_scoring

        settings = settings or self.settings()
        profile = self._require_profile()
        llm = self._llm(settings) if settings.matching.use_llm else None
        count = run_scoring(settings, self.tracker, profile, llm, log=run.add, limit=run.params.get("limit"))
        run.add(f"{count} vagas avaliadas.")
        return {"scored": count, "cost": self._track(llm, 0.0)}

    def _task_apply(self, run: TaskRun, settings: Settings | None = None, browser=None) -> dict[str, Any]:
        from autowork.pipeline import apply_queue

        settings = settings or self.settings()
        mode = run.params.get("mode")
        if mode in ("review", "auto", "dry_run"):
            settings.apply.mode = mode
        profile = self._require_profile()
        llm = self._llm(settings)
        ids = run.params.get("job_ids") or []
        jobs = [stored for stored in (self.tracker.get(job_id) for job_id in ids) if stored] if ids else None
        timeout = settings.monitor.confirm_timeout_minutes * 60 if run.origin == "monitor" else 6 * 3600
        ui = WebUI(self, run, timeout)
        labels = {"review": "revisão (pergunta antes de enviar)", "auto": "automático", "dry_run": "teste (não envia)"}
        run.add(f"Modo: {labels[settings.apply.mode]}")
        results = apply_queue(
            self.workspace, settings, profile, self.tracker, llm, ui, jobs=jobs, limit=run.params.get("limit"),
            sleep=self._sleeper(run), browser=browser, should_stop=self._stopper(run),
        )
        for job_id in ui.unanswered:
            self.tracker.set_status(job_id, "approved", "sem resposta no painel; fica para a próxima rodada")
        if not results:
            run.add("Nada na fila: aprove vagas na tela Vagas.")
        summary: dict[str, int] = {}
        for _, outcome in results:
            summary[outcome.status] = summary.get(outcome.status, 0) + 1
        try:
            self.tracker.export_csv(self.workspace.root / "candidaturas.csv")
        except OSError:
            pass
        return {"applications": len(results), "by_status": summary, "cost": self._track(llm, 0.0)}

    def _task_cycle(self, run: TaskRun) -> dict[str, Any]:
        from autowork.pipeline import open_browser, sites_enabled

        settings = self.settings()
        monitor = settings.monitor
        from_monitor = run.origin == "monitor"
        do_search = monitor.search if from_monitor else True
        do_score = monitor.score if from_monitor else True
        do_apply = monitor.apply if from_monitor else bool(run.params.get("apply", False))
        needs_browser = (do_search and sites_enabled(settings)) or do_apply
        result: dict[str, Any] = {}
        stop = self._stopper(run)

        def body(browser) -> None:
            if do_search and not stop():
                run.add("— Buscando vagas")
                result["search"] = self._task_search(run, settings, browser)
            if do_score and not stop() and self.profile() is not None:
                run.add("— Avaliando vagas")
                result["score"] = self._task_score(run, settings)
            if do_apply and not stop():
                run.add("— Candidatando-se às vagas aprovadas")
                result["apply"] = self._task_apply(run, settings, browser)

        if needs_browser and do_apply:
            with open_browser(self.workspace, settings) as browser:
                body(browser)
        else:
            body(None)
        if from_monitor:
            self.tracker.set_value("monitor:last_run", stamp())
        return result

    def _task_documents(self, run: TaskRun) -> dict[str, Any]:
        from autowork.documents.generate import generate_documents

        settings = self.settings()
        stored = self.tracker.get(run.params.get("job_id", ""))
        if stored is None:
            raise ValueError("Vaga não encontrada.")
        llm = self._llm(settings, required=False)
        documents = generate_documents(self.workspace, settings, self._require_profile(), stored.job, llm, force=bool(run.params.get("force")), log=run.add)
        return {
            "resume": str(documents.resume_pdf),
            "cover_letter": str(documents.cover_letter_pdf or ""),
            "cost": self._track(llm, 0.0),
        }

    def _task_connect(self, run: TaskRun) -> dict[str, Any]:
        from autowork.pipeline import open_browser

        settings = self.settings()
        if os.environ.get("AUTOWORK_HEADLESS", "").strip() in ("1", "true", "yes"):
            raise ConfigError("Aqui (Docker) o navegador não tem janela para você fazer login. Use a instalação local (install.sh) para conectar contas.")
        url = run.params.get("url") or "https://www.google.com"
        label = run.params.get("label") or url
        with open_browser(self.workspace, settings, headless=False) as browser:
            page = browser.new_page()
            try:
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception as error:  # noqa: BLE001
                run.add(f"Não abriu {url}: {error}")
            run.add(f"Navegador aberto em {url}. Faça login e confirme no painel.")
            done = self.ask(
                "connect", f"Conectar {label}",
                f"Uma janela do navegador do robô abriu em {label}. Faça login normalmente (com 2 fatores, se tiver). "
                "O login fica salvo no perfil do robô. Clique em Concluí quando terminar.",
                run, timeout_s=30 * 60,
            )
        if done and run.params.get("site"):
            self.tracker.set_value(f"connected:{run.params['site']}", stamp())
        return {"connected": bool(done)}

    def _require_profile(self) -> Profile:
        profile = self.profile()
        if profile is None:
            raise ConfigError("Preencha seu perfil primeiro (tela Meu perfil).")
        return profile

    # ------------------------------------------------------------------ monitor

    def monitor_state(self) -> dict[str, Any]:
        settings = self.settings()
        monitor = settings.monitor
        last = self.tracker.get_value("monitor:last_run") or ""
        next_run = ""
        if monitor.enabled:
            next_run = self._next_run(monitor, last).isoformat(timespec="seconds")
        return {
            "enabled": monitor.enabled, "interval_minutes": monitor.interval_minutes, "active_hours": list(monitor.active_hours),
            "search": monitor.search, "score": monitor.score, "apply": monitor.apply,
            "last_run": last, "next_run": next_run, "mode": settings.apply.mode,
        }

    def _next_run(self, monitor, last: str) -> datetime:
        now = datetime.now().astimezone()
        if not last:
            candidate = now
        else:
            try:
                candidate = datetime.fromisoformat(last) + timedelta(minutes=max(5, monitor.interval_minutes))
            except ValueError:
                candidate = now
        start, end = monitor.active_hours
        if start != end and not (start <= candidate.hour < end if start < end else (candidate.hour >= start or candidate.hour < end)):
            moved = candidate.replace(hour=start, minute=0, second=0, microsecond=0)
            if moved < candidate:
                moved += timedelta(days=1)
            candidate = moved
        return max(candidate, now) if candidate < now else candidate

    def monitor_tick(self) -> TaskRun | None:
        """Se chegou a hora, põe um ciclo na fila. Chamado pelo monitor a cada poucos segundos."""
        try:
            settings = self.settings()
        except ConfigError:
            return None
        if not settings.monitor.enabled or self.busy():
            return None
        last = self.tracker.get_value("monitor:last_run") or ""
        if self._next_run(settings.monitor, last) > datetime.now().astimezone():
            return None
        self.tracker.set_value("monitor:last_run", stamp())
        return self.submit("cycle", {}, origin="monitor")

    def _monitor_loop(self) -> None:
        while not self.shutdown_event.wait(self.sleep_check):
            try:
                self.monitor_tick()
            except Exception:  # noqa: BLE001 - o monitor nunca morre
                pass
