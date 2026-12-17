"""As etapas do Auto_work, sem tela: buscar, filtrar, avaliar e se candidatar. A linha de comando e o
painel web chamam estas funções."""

from __future__ import annotations

import random
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from autowork.config import Settings, Workspace, chromium_path
from autowork.db import StoredJob, Tracker
from autowork.filters import judge
from autowork.llm import LLM
from autowork.matching import lexical_score, score_jobs
from autowork.models import Profile
from autowork.sources import Http, search_all

Log = Callable[[str], None]


@dataclass
class SearchStats:
    found: int = 0
    new: int = 0
    kept: int = 0
    filtered: int = 0
    per_source: dict[str, int] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def make_http(workspace: Workspace, settings: Settings) -> Http:
    return Http(workspace.cache_dir, settings.search.cache_minutes, settings.search.requests_per_minute)


def run_search(workspace: Workspace, settings: Settings, tracker: Tracker, profile: Profile | None, log: Log = print, http: Http | None = None) -> SearchStats:
    if not settings.search.keywords:
        raise ValueError("Defina search.keywords no config.yaml (ou rode 'autowork perfil importar' para sugerir).")
    own_http = http is None
    http = http or make_http(workspace, settings)
    try:
        report = search_all(settings.search, http, log)
    finally:
        if own_http:
            http.close()
    country = profile.personal.country if profile else "Brasil"
    stats = SearchStats(found=len(report.jobs), per_source=report.per_source, errors=report.errors)
    for job in report.jobs:
        if not tracker.upsert_job(job):
            continue
        stats.new += 1
        verdict = judge(job, settings.search, country)
        if verdict.keep:
            stats.kept += 1
        else:
            stats.filtered += 1
            tracker.set_status(job.id, "filtered", verdict.reason)
    tracker.event(None, "search", f"{stats.found} encontradas, {stats.new} novas, {stats.kept} passaram no filtro")
    return stats


def refilter(settings: Settings, tracker: Tracker, profile: Profile | None) -> tuple[int, int]:
    """Aplica de novo os filtros às vagas novas e às descartadas (depois de mudar o config.yaml)."""
    country = profile.personal.country if profile else "Brasil"
    kept = dropped = 0
    for stored in tracker.jobs(("new", "filtered")):
        verdict = judge(stored.job, settings.search, country)
        if verdict.keep and stored.status == "filtered":
            tracker.set_status(stored.id, "new")
            kept += 1
        elif not verdict.keep and stored.status == "new":
            tracker.set_status(stored.id, "filtered", verdict.reason)
            dropped += 1
    return kept, dropped


def run_scoring(settings: Settings, tracker: Tracker, profile: Profile, llm: LLM | None, log: Log = print, limit: int | None = None) -> int:
    """Dá nota às vagas novas. Sem IA (use_llm: false), a nota vem da sobreposição de habilidades."""
    pending = tracker.jobs(("new",))
    if not pending:
        return 0
    pending.sort(key=lambda stored: lexical_score(stored.job, profile), reverse=True)
    pending = pending[: limit or settings.matching.max_jobs_to_score]
    if not settings.matching.use_llm or llm is None:
        for stored in pending:
            score = min(100, int(lexical_score(stored.job, profile) * 100))
            _scored(settings, tracker, stored, score, {"reasons": ["nota sem IA: habilidades do perfil citadas na vaga"], "verdict": ""})
        return len(pending)
    results = score_jobs(llm, settings.llm.fast_model, profile, [stored.job for stored in pending], settings.matching.batch_size, log)
    for stored in pending:
        result = results.get(stored.id)
        if result is None:
            continue
        _scored(settings, tracker, stored, result.score, result.model_dump(exclude={"index", "score"}))
    return len(results)


def _scored(settings: Settings, tracker: Tracker, stored: StoredJob, score: int, details: dict) -> None:
    tracker.set_score(stored.id, score, details)
    if settings.matching.auto_approve and score >= settings.matching.min_score:
        tracker.set_status(stored.id, "approved", f"nota {score} ≥ {settings.matching.min_score}")
    else:
        tracker.set_status(stored.id, "scored")


def apply_queue(
    workspace: Workspace,
    settings: Settings,
    profile: Profile,
    tracker: Tracker,
    llm: LLM,
    ui,
    jobs: list[StoredJob] | None = None,
    limit: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> list[tuple[StoredJob, object]]:
    """Candidata-se às vagas aprovadas (ou às dadas), uma por vez, com pausa entre elas e limite diário."""
    from autowork.apply.browser import BrowserSession
    from autowork.apply.hints import load_hints
    from autowork.apply.runner import Applier

    queue = jobs if jobs is not None else tracker.jobs(("approved",))
    queue = queue[: limit or settings.apply.max_applications_per_run]
    results: list[tuple[StoredJob, object]] = []
    if not queue:
        return results
    hints = load_hints(workspace.root)
    session = BrowserSession(
        workspace.browser_profile(settings), settings.apply.headless, chromium_path(settings), settings.browser.slow_mo_ms
    )
    with session as browser:
        applier = Applier(workspace, settings, profile, tracker, llm, ui, browser, hints)
        for index, stored in enumerate(queue):
            if tracker.sent_today() >= settings.apply.max_applications_per_day:
                ui.log(f"Limite diário de {settings.apply.max_applications_per_day} candidaturas atingido. O resto fica para amanhã.")
                break
            ui.log(f"[{index + 1}/{len(queue)}] {stored.job.title} — {stored.job.company}")
            outcome = applier.apply(stored)
            results.append((stored, outcome))
            ui.log(f"   → {outcome.words()} (US$ {outcome.cost:.3f})")
            if index < len(queue) - 1 and outcome.status in ("submitted", "unconfirmed", "dry_run", "blocked"):
                low, high = settings.apply.delay_between_applications_s
                pause = random.uniform(min(low, high), max(low, high))
                ui.log(f"   Pausa de {pause:.0f}s antes da próxima (ritmo humano, sem sobrecarregar os sites)…")
                sleep(pause)
    return results
