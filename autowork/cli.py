"""A linha de comando do Auto_work (em português). Rode `autowork --help`."""

from __future__ import annotations

import shutil
import sys
import webbrowser
from importlib.resources import files
from pathlib import Path
from typing import Optional

import typer
import yaml
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table

from autowork.config import ConfigError, Settings, Workspace, api_key, chromium_path
from autowork.db import STATUS_LABELS, StoredJob, Tracker
from autowork.llm import LLM, LLMAuthError, LLMCreditError, LLMError
from autowork.models import Job, Profile

app = typer.Typer(help="Auto_work: busca vagas, adapta seu currículo e se candidata com IA (OpenRouter).", no_args_is_help=True)


def _version(value: bool) -> None:
    if value:
        from autowork import __version__

        console.print(f"Auto_work {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    versao: bool = typer.Option(False, "--version", "--versao", callback=_version, is_eager=True, help="Mostra a versão e sai."),
) -> None:
    """Auto_work: busca vagas, adapta seu currículo e se candidata com IA (OpenRouter)."""
perfil_app = typer.Typer(help="Seu perfil de candidato (profile.yaml).", no_args_is_help=True)
respostas_app = typer.Typer(help="Banco de respostas para perguntas dos formulários.", invoke_without_command=True)
app.add_typer(perfil_app, name="perfil")
app.add_typer(respostas_app, name="respostas")
console = Console()


# ---------------------------------------------------------------------------- utilidades


class State:
    def __init__(self) -> None:
        self.workspace = Workspace()
        self._settings: Settings | None = None
        self._tracker: Tracker | None = None
        self._llm: LLM | None = None

    @property
    def settings(self) -> Settings:
        if self._settings is None:
            self._settings = self.workspace.settings()
        return self._settings

    @property
    def tracker(self) -> Tracker:
        if self._tracker is None:
            self._tracker = Tracker(self.workspace.db_file)
        return self._tracker

    def llm(self) -> LLM:
        if self._llm is None:
            self._llm = LLM(self.settings.llm)
        return self._llm

    def profile(self) -> Profile:
        from autowork.profile import load_profile

        return load_profile(self.workspace)


state = State()


def fail(message: str) -> None:
    console.print(f"[bold red]✗[/] {message}")
    raise typer.Exit(1)


def handle_errors(function):
    import functools

    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except (ConfigError, LLMAuthError, LLMCreditError, ValueError) as error:
            fail(str(error))
        except LLMError as error:
            fail(f"A IA falhou: {error}")
        except RuntimeError as error:
            fail(str(error))

    return wrapper


def short_id(job_id: str) -> str:
    return job_id


def job_row(stored: StoredJob) -> tuple[str, ...]:
    job = stored.job
    score = "" if stored.score is None else str(stored.score)
    where = job.location or ("Remoto" if job.remote else "")
    return (stored.id, score, job.title[:60], job.company[:30], where[:28], STATUS_LABELS.get(stored.status, stored.status))


def jobs_table(rows: list[StoredJob], title: str) -> Table:
    table = Table(title=title, show_lines=False, header_style="bold")
    for column in ("ID", "Nota", "Vaga", "Empresa", "Local", "Status"):
        table.add_column(column, overflow="fold")
    for stored in rows:
        table.add_row(*job_row(stored))
    return table


class ConsoleUI:
    """Como a candidatura fala com você no terminal."""

    def log(self, line: str) -> None:
        console.print(f"[dim]{line}[/]" if line.startswith("  ·") else line)

    def ask_human(self, reason: str) -> bool:
        console.print(Panel(f"{reason}\n\nFaça isso na janela do navegador.", title="🙋 O robô precisa de você", border_style="yellow"))
        answer = Prompt.ask("Pressione Enter quando terminar, ou digite [bold]p[/] para pular esta vaga", default="", show_default=False)
        return answer.strip().lower() not in ("p", "pular", "n")

    def confirm_submit(self, job: Job, fields: list[dict[str, str]], summary: str) -> bool:
        table = Table(title=f"O que foi preenchido — {job.title} ({job.company})", header_style="bold")
        table.add_column("Pergunta", overflow="fold", max_width=60)
        table.add_column("Resposta", overflow="fold", max_width=70)
        for field in fields:
            table.add_row(field["question"], field["answer"])
        console.print(table)
        if summary:
            console.print(f"[dim]Resumo da IA: {summary}[/]")
        console.print("Confira também na janela do navegador; você pode corrigir algo lá antes de responder.")
        return Confirm.ask("[bold]Enviar esta candidatura?[/]", default=False)


# ---------------------------------------------------------------------------- comandos


@app.command()
def iniciar() -> None:
    """Prepara a pasta de trabalho: config.yaml, .env e um perfil de exemplo (profile.example.yaml)."""
    root = state.workspace.root
    templates = files("autowork") / "templates"
    created = []
    for name, target in (("config.example.yaml", "config.yaml"), ("profile.example.yaml", "profile.example.yaml"), ("env.example", ".env")):
        path = root / target
        if path.exists():
            continue
        path.write_text((templates / name).read_text(encoding="utf-8"), encoding="utf-8")
        created.append(target)
    state.workspace.data_dir
    console.print(f"Pasta de trabalho: [bold]{root}[/]")
    if created:
        console.print("Criados: " + ", ".join(created))
    console.print(
        "\nPróximos passos:\n"
        "  1. [bold]autowork painel[/]: abre o painel no navegador\n"
        "  2. Em Configurações, coloque sua chave da OpenRouter\n"
        "  3. Em Meu perfil, envie seu currículo: a IA preenche tudo\n"
        "  4. Em Fontes, escolha palavras-chave e sites, e clique em Buscar agora\n"
        "[dim]Pelo terminal: autowork perfil importar CURRICULO.pdf · autowork rodar · autowork --help[/]"
    )


@perfil_app.command("importar")
@handle_errors
def perfil_importar(arquivo: Path = typer.Argument(..., help="Seu currículo: PDF, DOCX ou TXT")) -> None:
    """Lê seu currículo com IA e cria/atualiza o profile.yaml (o que você já preencheu é mantido)."""
    from autowork.profile import extract_profile, merge_profiles, read_resume_text, save_profile

    text = read_resume_text(arquivo)
    console.print(f"Li {len(text)} caracteres de {arquivo.name}. Pedindo à IA para organizar…")
    extracted = extract_profile(state.llm(), state.settings.llm.fast_model, text)
    profile = extracted.profile
    if state.workspace.profile_file.is_file():
        profile = merge_profiles(state.profile(), profile)
    path = save_profile(state.workspace, profile)
    console.print(f"[green]✓[/] Perfil salvo em {path}. [bold]Revise[/] (principalmente preferências, pretensão salarial e diversidade).")
    config = state.workspace.config_file
    raw = yaml.safe_load(config.read_text(encoding="utf-8")) if config.is_file() else {}
    raw = raw or {}
    search = raw.setdefault("search", {})
    changed = False
    if not search.get("keywords") and extracted.suggested_keywords:
        search["keywords"] = extracted.suggested_keywords
        changed = True
    if not search.get("locations") and extracted.suggested_locations:
        search["locations"] = extracted.suggested_locations
        changed = True
    if changed:
        config.write_text(yaml.safe_dump(raw, allow_unicode=True, sort_keys=False), encoding="utf-8")
        console.print(f"Sugeri palavras-chave em config.yaml: {', '.join(extracted.suggested_keywords)}")
    console.print(f"[dim]Custo: US$ {state.llm().usage.cost:.4f}[/]")


@perfil_app.command("mostrar")
@handle_errors
def perfil_mostrar() -> None:
    """Mostra um resumo do seu perfil e o que está faltando."""
    profile = state.profile()
    personal = profile.personal
    console.print(Panel(
        f"[bold]{profile.name}[/] — {profile.headline}\n{personal.email} · {personal.phone} · {personal.city}/{personal.state}\n"
        f"{profile.years_of_experience()} anos de experiência · {len(profile.experience)} experiências · {len(profile.skills)} habilidades",
        title="Perfil",
    ))
    for warning in profile_warnings(profile):
        console.print(f"[yellow]![/] {warning}")


def profile_warnings(profile: Profile) -> list[str]:
    warnings = []
    personal = profile.personal
    if not personal.email:
        warnings.append("Sem e-mail no perfil: quase todo formulário pede.")
    if not personal.phone:
        warnings.append("Sem telefone no perfil.")
    if not profile.preferences.salary_expectation:
        warnings.append("Sem pretensão salarial (preferences.salary_expectation): campos numéricos vão parar para te perguntar.")
    if not profile.experience:
        warnings.append("Nenhuma experiência no perfil.")
    if not profile.documents.cpf:
        warnings.append("Sem CPF (documents.cpf): a Gupy pede no cadastro. Opcional, fica só no seu computador.")
    return warnings


@app.command()
@handle_errors
def buscar() -> None:
    """Busca vagas em todas as fontes ativadas e aplica os filtros."""
    from autowork.pipeline import run_search

    from autowork.pipeline import sites_enabled

    profile = _maybe_profile()
    settings = state.settings
    llm = state.llm() if sites_enabled(settings) and api_key() else None
    interactive = sys.stdin.isatty() and not settings.apply.headless
    stats = run_search(
        state.workspace, settings, state.tracker, profile, log=lambda line: console.print(f"[dim]{line}[/]"), llm=llm,
        ask_human=ConsoleUI().ask_human if interactive else None,
    )
    table = Table(title="Busca", header_style="bold")
    table.add_column("Fonte")
    table.add_column("Vagas", justify="right")
    for name, count in stats.per_source.items():
        table.add_row(name, str(count))
    console.print(table)
    for name, error in stats.errors.items():
        console.print(f"[yellow]! {name}:[/] {error}")
    console.print(f"[bold]{stats.found}[/] encontradas · [bold]{stats.new}[/] novas · [green]{stats.kept}[/] passaram no filtro · {stats.filtered} descartadas")


def _maybe_profile() -> Profile | None:
    try:
        return state.profile()
    except ConfigError:
        return None


@app.command()
@handle_errors
def filtrar() -> None:
    """Aplica de novo os filtros do config.yaml às vagas novas e descartadas."""
    from autowork.pipeline import refilter

    kept, dropped = refilter(state.settings, state.tracker, _maybe_profile())
    console.print(f"{kept} vagas voltaram · {dropped} descartadas agora")


@app.command()
@handle_errors
def avaliar(limite: Optional[int] = typer.Option(None, help="Quantas vagas avaliar (padrão: matching.max_jobs_to_score)")) -> None:
    """Dá uma nota de 0 a 100 às vagas novas, com os motivos (IA)."""
    from autowork.pipeline import run_scoring

    llm = state.llm() if state.settings.matching.use_llm else None
    count = run_scoring(state.settings, state.tracker, state.profile(), llm, log=lambda line: console.print(f"[dim]{line}[/]"), limit=limite)
    console.print(f"[green]✓[/] {count} vagas avaliadas." + (f" [dim]Custo: US$ {llm.usage.cost:.4f}[/]" if llm else ""))
    best = [stored for stored in state.tracker.jobs(("scored", "approved"), limit=15)]
    if best:
        console.print(jobs_table(best, "Melhores vagas"))


@app.command()
@handle_errors
def vagas(
    status: Optional[str] = typer.Option(None, help="Filtra por status: new, scored, approved, submitted, blocked…"),
    limite: int = typer.Option(40, help="Quantas mostrar"),
) -> None:
    """Lista as vagas guardadas."""
    statuses = tuple(status.split(",")) if status else ("new", "scored", "approved", "submitted", "unconfirmed", "blocked", "failed", "dry_run")
    console.print(jobs_table(state.tracker.jobs(statuses, limit=limite), "Vagas"))
    counts = state.tracker.counts()
    console.print(" · ".join(f"{STATUS_LABELS.get(name, name)}: {count}" for name, count in sorted(counts.items())))


@app.command()
@handle_errors
def vaga(job_id: str = typer.Argument(..., help="ID da vaga (ou um pedaço único dele)")) -> None:
    """Mostra os detalhes de uma vaga, a avaliação e o histórico de candidaturas."""
    stored = _job(job_id)
    job = stored.job
    details = stored.score_details or {}
    body = [
        f"[bold]{job.title}[/] — {job.company}",
        f"{job.location or ''} {'(remota' + (': ' + job.region if job.region else '') + ')' if job.remote else ''}",
        f"Fonte: {job.source} · Publicada: {job.posted_at.date() if job.posted_at else '?'} · Contrato: {job.employment_type or '?'} · Salário: {job.salary or '?'}",
        f"Link: {job.url}",
        f"Status: {STATUS_LABELS.get(stored.status, stored.status)} {('— ' + stored.status_reason) if stored.status_reason else ''}",
    ]
    if stored.score is not None:
        body.append(f"\n[bold]Nota {stored.score}[/] ({details.get('verdict', '')})")
        body += [f"  + {reason}" for reason in details.get("reasons", [])]
        body += [f"  − falta: {item}" for item in details.get("missing", [])]
    console.print(Panel("\n".join(body), title=stored.id))
    console.print(job.description[:1500] + ("…" if len(job.description) > 1500 else ""))
    for application in state.tracker.applications(job.id):
        console.print(
            f"\n[bold]Candidatura #{application['id']}[/] {application['started_at']} · {application['mode']} · "
            f"{STATUS_LABELS.get(application['status'], application['status'])} {application['reason']}\n"
            f"  {application['evidence']}\n  print: {application['screenshot']}"
        )


def _job(job_id: str) -> StoredJob:
    stored = state.tracker.find(job_id)
    if stored is None:
        fail(f"Vaga '{job_id}' não encontrada (ou o pedaço de ID combina com mais de uma).")
    return stored


@app.command()
@handle_errors
def aprovar(ids: list[str] = typer.Argument(..., help="IDs das vagas")) -> None:
    """Coloca vagas na fila de candidatura."""
    for job_id in ids:
        stored = _job(job_id)
        state.tracker.set_status(stored.id, "approved", "aprovada por você")
        console.print(f"[green]✓[/] {stored.job.title} — {stored.job.company}")


@app.command()
@handle_errors
def ignorar(ids: list[str] = typer.Argument(..., help="IDs das vagas")) -> None:
    """Tira vagas da fila (não serão candidatadas)."""
    for job_id in ids:
        stored = _job(job_id)
        state.tracker.set_status(stored.id, "skipped", "ignorada por você")
        console.print(f"[dim]– {stored.job.title} — {stored.job.company}[/]")


@app.command()
@handle_errors
def revisar(nota_minima: int = typer.Option(0, help="Só mostra vagas com nota a partir desta")) -> None:
    """Passa pelas vagas avaliadas, uma a uma, para você aprovar (a) ou ignorar (i)."""
    pending = [stored for stored in state.tracker.jobs(("scored",)) if (stored.score or 0) >= nota_minima]
    if not pending:
        console.print("Nenhuma vaga avaliada esperando revisão. Rode 'autowork buscar' e 'autowork avaliar'.")
        return
    for index, stored in enumerate(pending, 1):
        job, details = stored.job, stored.score_details
        console.print(Panel(
            f"[bold]{job.title}[/] — {job.company}\n{job.location} {'(remota)' if job.remote else ''} · {job.salary}\n{job.url}\n\n"
            f"[bold]Nota {stored.score}[/]: " + "; ".join(details.get("reasons", [])) +
            (("\n[yellow]Falta:[/] " + "; ".join(details.get("missing", []))) if details.get("missing") else ""),
            title=f"{index}/{len(pending)}",
        ))
        choice = Prompt.ask("[a]provar, [i]gnorar, [p]ular, [s]air", choices=["a", "i", "p", "s"], default="p")
        if choice == "s":
            break
        if choice == "a":
            state.tracker.set_status(stored.id, "approved", "aprovada por você")
        elif choice == "i":
            state.tracker.set_status(stored.id, "skipped", "ignorada por você")


@app.command()
@handle_errors
def adicionar(
    url: str = typer.Argument(..., help="Link da vaga (página de candidatura)"),
    titulo: str = typer.Option("", help="Título da vaga"),
    empresa: str = typer.Option("", help="Empresa"),
    descricao: str = typer.Option("", help="Texto da vaga (ajuda a adaptar o currículo)"),
) -> None:
    """Adiciona uma vaga que você achou em outro lugar e já a coloca na fila."""
    from urllib.parse import urlsplit

    from autowork.config import allowed_restricted_hosts
    from autowork.filters import blocked_host

    if blocked := blocked_host(url, allowed_restricted_hosts(state.settings.search)):
        fail(f"{blocked} proíbe robôs nos termos de uso. Candidate-se por lá você mesmo, ou libere o site em search.sites (accept_terms_risk).")
    job = Job(source="manual", external_id="", title=titulo or "Vaga", company=empresa or (urlsplit(url).hostname or ""), url=url, description=descricao)
    state.tracker.upsert_job(job)
    state.tracker.set_status(job.id, "approved", "adicionada por você")
    console.print(f"[green]✓[/] Adicionada e aprovada: {job.id}")


@app.command()
@handle_errors
def documentos(job_id: str = typer.Argument(...), refazer: bool = typer.Option(False, help="Gera de novo mesmo se já existir")) -> None:
    """Gera o currículo e a carta de apresentação sob medida para uma vaga (PDF)."""
    from autowork.documents.generate import generate_documents

    stored = _job(job_id)
    llm = state.llm() if api_key() else None
    docs = generate_documents(state.workspace, state.settings, state.profile(), stored.job, llm, force=refazer, log=console.print)
    console.print(f"[green]✓[/] Currículo: {docs.resume_pdf}")
    if docs.cover_letter_pdf:
        console.print(f"[green]✓[/] Carta: {docs.cover_letter_pdf}")
    if llm:
        console.print(f"[dim]Custo: US$ {llm.usage.cost:.4f}[/]")


def _apply(ids: list[str] | None, modo: str | None, limite: int | None) -> None:
    from autowork.pipeline import apply_queue

    settings = state.settings
    if modo:
        if modo not in ("review", "auto", "dry_run"):
            fail("Modo deve ser review, auto ou dry_run.")
        settings.apply.mode = modo
    if settings.apply.mode == "auto" and not sys.stdin.isatty():
        settings.apply.interactive = False
    profile = state.profile()
    for warning in profile_warnings(profile):
        console.print(f"[yellow]![/] {warning}")
    jobs = [_job(job_id) for job_id in ids] if ids else None
    labels = {"review": "REVISÃO (pergunta antes de enviar)", "auto": "AUTOMÁTICO (envia sozinho)", "dry_run": "TESTE (nunca envia)"}
    console.print(Panel(f"Modo: [bold]{labels[settings.apply.mode]}[/]", border_style="cyan"))
    results = apply_queue(state.workspace, settings, profile, state.tracker, state.llm(), ConsoleUI(), jobs=jobs, limit=limite)
    if not results:
        console.print("Nada na fila. Aprove vagas com 'autowork revisar' ou 'autowork aprovar ID'.")
        return
    table = Table(title="Resultado", header_style="bold")
    for column in ("Vaga", "Empresa", "Resultado", "Detalhe", "US$"):
        table.add_column(column, overflow="fold")
    for stored, outcome in results:
        table.add_row(stored.job.title[:50], stored.job.company[:25], STATUS_LABELS.get(outcome.status, outcome.status), outcome.evidence or outcome.words(), f"{outcome.cost:.3f}")
    console.print(table)
    _export_quietly()


@app.command()
@handle_errors
def candidatar(
    ids: Optional[list[str]] = typer.Argument(None, help="IDs das vagas (sem IDs: a fila de aprovadas)"),
    modo: Optional[str] = typer.Option(None, help="review (padrão), auto ou dry_run"),
    limite: Optional[int] = typer.Option(None, help="Máximo de candidaturas nesta rodada"),
) -> None:
    """Candidata-se às vagas aprovadas (ou às indicadas)."""
    _apply(ids, modo, limite)


@app.command()
@handle_errors
def rodar(
    modo: Optional[str] = typer.Option(None, help="review, auto ou dry_run"),
    limite: Optional[int] = typer.Option(None, help="Máximo de candidaturas"),
    sem_candidatar: bool = typer.Option(False, help="Só busca e avalia"),
) -> None:
    """Tudo de uma vez: busca, filtra, avalia e se candidata às aprovadas."""
    buscar()
    avaliar(None)
    if not state.settings.matching.auto_approve:
        console.print("[dim]matching.auto_approve está desligado: aprove as vagas com 'autowork revisar' (abrindo agora).[/]")
        if sys.stdin.isatty():
            revisar(state.settings.matching.min_score)
    if not sem_candidatar:
        _apply(None, modo, limite)


@respostas_app.callback()
@handle_errors
def respostas(ctx: typer.Context, pendentes: bool = typer.Option(False, help="Só as que a IA criou e você ainda não revisou")) -> None:
    """Lista o banco de respostas. As que a IA deu ficam 'para revisar' até você confirmar."""
    if ctx.invoked_subcommand:
        return
    rows = [row for row in state.tracker.answers() if not pendentes or row["needs_review"]]
    table = Table(title="Banco de respostas", header_style="bold")
    for column in ("Pergunta", "Resposta", "Origem", "Usos"):
        table.add_column(column, overflow="fold")
    for row in rows:
        origin = "[yellow]IA, revisar[/]" if row["needs_review"] else ("você" if row["source"] == "user" else row["source"])
        table.add_row(row["question"][:80], row["answer"][:80], origin, str(row["uses"]))
    console.print(table)


@respostas_app.command("revisar")
@handle_errors
def respostas_revisar() -> None:
    """Revisa uma a uma as respostas que a IA deu: confirmar, corrigir ou apagar."""
    for row in [row for row in state.tracker.answers() if row["needs_review"]]:
        console.print(Panel(f"[bold]{row['question']}[/]\n\n{row['answer']}", title="Resposta da IA"))
        choice = Prompt.ask("[c]onfirmar, [e]ditar, [a]pagar, [p]ular, [s]air", choices=["c", "e", "a", "p", "s"], default="c")
        if choice == "s":
            break
        if choice == "c":
            state.tracker.review_answer(row["key"])
        elif choice == "e":
            state.tracker.review_answer(row["key"], Prompt.ask("Nova resposta"))
        elif choice == "a":
            state.tracker.delete_answer(row["key"])


@respostas_app.command("adicionar")
@handle_errors
def respostas_adicionar(pergunta: str, resposta: str) -> None:
    """Ensina uma resposta: na próxima vez que um formulário perguntar isso, o robô usa a sua."""
    state.tracker.set_answer(pergunta, resposta, source="user")
    console.print("[green]✓[/] Resposta salva.")


@app.command()
@handle_errors
def contas(mostrar_senha: bool = typer.Option(False, help="Mostra a senha usada nos sites de vagas")) -> None:
    """Sites de vagas onde o robô criou conta com seu e-mail."""
    from autowork.vault import Vault

    table = Table(title="Contas em sites de vagas", header_style="bold")
    for column in ("Site", "E-mail", "Criada em"):
        table.add_column(column)
    for account in state.tracker.accounts():
        table.add_row(account["host"], account["email"], account["created_at"])
    console.print(table)
    vault = Vault(state.tracker, state.workspace.data_dir / "secret.key")
    if mostrar_senha:
        console.print(f"Senha usada nessas contas: [bold]{vault.account_password()}[/]")
    else:
        console.print("[dim]Use --mostrar-senha para ver a senha (ela nunca é enviada à IA).[/]")


@app.command()
@handle_errors
def navegador(url: str = typer.Argument("https://portal.gupy.io", help="Endereço para abrir")) -> None:
    """Abre o navegador do robô para você fazer login em sites (os logins ficam salvos)."""
    from autowork.apply.browser import BrowserSession

    settings = state.settings
    with BrowserSession(state.workspace.browser_profile(settings), False, chromium_path(settings)) as browser:
        page = browser.new_page()
        page.goto(url)
        Prompt.ask("Faça login onde quiser. Pressione Enter aqui para fechar o navegador", default="", show_default=False)


@app.command()
@handle_errors
def painel(
    porta: int = typer.Option(8765, help="Porta local"),
    abrir: bool = typer.Option(True, help="Abre no navegador"),
    host: str = typer.Option("127.0.0.1", help="Endereço (deixe 127.0.0.1: o painel não tem senha)"),
) -> None:
    """Abre o painel (front-end) e liga o robô: fila de tarefas, monitoramento e perguntas para você."""
    import threading

    import uvicorn

    from autowork.web.app import create_app

    url = f"http://127.0.0.1:{porta}"
    console.print(Panel(f"Painel em [bold]{url}[/]\nPasta de trabalho: {state.workspace.root}\n(Ctrl+C para sair)", title="Auto_work", border_style="cyan"))
    if host not in ("127.0.0.1", "localhost"):
        console.print("[yellow]![/] O painel não tem senha: só exponha fora do seu computador atrás de algo que proteja o acesso.")
    if abrir:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(state.workspace), host=host, port=porta, log_level="warning")


@app.command()
@handle_errors
def monitorar(
    intervalo: Optional[int] = typer.Option(None, help="Minutos entre as rodadas (padrão: monitor.interval_minutes)"),
    candidatar: Optional[bool] = typer.Option(None, help="Candidata-se às aprovadas em cada rodada (padrão: monitor.apply)"),
    rodadas: int = typer.Option(0, help="Para depois de N rodadas (0 = sem fim)"),
) -> None:
    """Fica de plantão no terminal: busca, avalia e (se quiser) se candidata de tempos em tempos."""
    import time

    count = 0
    while True:
        count += 1
        settings = state.workspace.settings()
        state._settings = settings
        minutes = intervalo or settings.monitor.interval_minutes
        console.rule(f"Rodada {count}")
        try:
            buscar()
        except typer.Exit:
            pass
        if state.workspace.profile_file.is_file():
            try:
                avaliar(None)
            except typer.Exit:
                pass
            if candidatar if candidatar is not None else settings.monitor.apply:
                try:
                    _apply(None, None, None)
                except typer.Exit:
                    pass
        if rodadas and count >= rodadas:
            break
        console.print(f"[dim]Próxima rodada em {minutes} minutos (Ctrl+C para parar).[/]")
        time.sleep(max(5, minutes) * 60)


@app.command()
@handle_errors
def exportar(arquivo: Path = typer.Argument(Path("candidaturas.csv"))) -> None:
    """Exporta o histórico de candidaturas para CSV (Excel / Planilhas Google)."""
    count = state.tracker.export_csv(arquivo)
    console.print(f"[green]✓[/] {count} candidaturas em {arquivo}")


def _export_quietly() -> None:
    try:
        state.tracker.export_csv(state.workspace.root / "candidaturas.csv")
    except OSError:
        console.print("[yellow]![/] Não consegui salvar candidaturas.csv (ele está aberto em outro programa?).")


@app.command()
@handle_errors
def status() -> None:
    """Resumo: vagas por status, candidaturas de hoje e gasto com IA."""
    tracker = state.tracker
    counts = tracker.counts()
    table = Table(title="Auto_work", header_style="bold")
    table.add_column("Status")
    table.add_column("Vagas", justify="right")
    for name in STATUS_LABELS:
        if counts.get(name):
            table.add_row(STATUS_LABELS[name], str(counts[name]))
    console.print(table)
    console.print(f"Candidaturas nas últimas 24h: {tracker.sent_today()} · Gasto total com IA nas candidaturas: US$ {tracker.total_cost():.3f}")


@app.command()
def diagnostico(testar_ia: bool = typer.Option(False, help="Faz uma chamada mínima à OpenRouter para testar a chave")) -> None:
    """Confere se está tudo pronto: configuração, chave, perfil e navegador."""
    ok = True

    def check(passed: bool, good: str, bad: str) -> None:
        nonlocal ok
        ok = ok and passed
        console.print(f"[green]✓[/] {good}" if passed else f"[red]✗[/] {bad}")

    workspace = state.workspace
    console.print(f"Pasta de trabalho: {workspace.root}")
    try:
        settings = workspace.settings()
        check(True, "config.yaml válido" if workspace.config_file.is_file() else "config.yaml ausente: usando padrões", "")
    except ConfigError as error:
        check(False, "", str(error))
        raise typer.Exit(1)
    check(bool(api_key()), "Chave da OpenRouter encontrada", "Falta OPENROUTER_API_KEY no .env")
    check(bool(settings.search.keywords), f"Palavras-chave: {', '.join(settings.search.keywords)}", "Defina search.keywords no config.yaml")
    enabled = [name for name, source in settings.search.sources.items() if source.enabled]
    check(bool(enabled), f"Fontes ativas: {', '.join(enabled)}", "Nenhuma fonte ativa em search.sources")
    try:
        profile = state.profile()
        check(True, f"Perfil: {profile.name or '(sem nome)'}", "")
        for warning in profile_warnings(profile):
            console.print(f"  [yellow]![/] {warning}")
    except ConfigError as error:
        check(False, "", str(error))
    try:
        from playwright.sync_api import sync_playwright

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True, executable_path=chromium_path(settings) or None)
            browser.close()
        check(True, "Navegador (Chromium do Playwright) funcionando", "")
    except Exception as error:  # noqa: BLE001
        check(False, "", f"Navegador não abriu: {str(error).splitlines()[0]}. Rode: playwright install chromium")
    if settings.email.imap_host:
        from autowork.config import imap_password

        check(bool(imap_password()), f"E-mail para códigos: {settings.email.address}", "Falta AUTOWORK_IMAP_PASSWORD no .env")
    if testar_ia and api_key():
        try:
            llm = LLM(settings.llm)
            llm.chat(settings.llm.fast_model, [{"role": "user", "content": "Responda só: ok"}], max_tokens=5)
            check(True, f"OpenRouter respondeu ({settings.llm.fast_model}), custo US$ {llm.usage.cost:.5f}", "")
        except LLMError as error:
            check(False, "", f"OpenRouter: {error}")
    console.print("\n[bold green]Tudo pronto![/]" if ok else "\n[bold yellow]Corrija os itens acima.[/]")


if __name__ == "__main__":  # pragma: no cover
    app()
