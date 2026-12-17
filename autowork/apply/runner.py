"""Uma candidatura do começo ao fim: confere se a vaga está aberta, prepara os documentos, abre a
página, deixa a IA preencher cada tela, envia (ou pergunta antes, ou não envia, conforme o modo),
confere a confirmação e registra tudo."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from autowork.apply.agent import AgentResult, FormAgent
from autowork.apply.browser import BrowserSession
from autowork.apply.hints import Hint, guidance_for
from autowork.apply.liveness import is_closed
from autowork.apply.mail import MailReader
from autowork.apply.tools import ApplyContext, PageDriver, base_domain
from autowork.apply.verify import classify, settle
from autowork.apply import email_apply
from autowork.config import Settings, Workspace, allowed_restricted_hosts, imap_password, smtp_password
from autowork.db import SENT, StoredJob, Tracker
from autowork.documents.generate import JobDocuments, generate_documents
from autowork.filters import blocked_host
from autowork.llm import LLM
from autowork.models import Job, Profile, normalize
from autowork.vault import Vault

MAX_ROUNDS = 8
REASONS = {
    "captcha": "um CAPTCHA precisa de você",
    "login": "o site pede um login que não deu para fazer",
    "closed": "a vaga está encerrada",
    "missing_info": "falta um dado que não pode ser inventado",
    "assessment": "a vaga pede um teste/vídeo que só você pode fazer",
    "broken_page": "a página não funcionou",
    "stuck": "a IA andou em círculos",
    "budget": "o teto de gasto por candidatura foi atingido",
    "llm_error": "a IA falhou",
    "refused_by_form": "o formulário recusou o envio",
    "user_declined": "você decidiu não enviar",
    "already_applied": "você já tinha se candidatado",
    "page_not_loaded": "a página da vaga não abriu",
    "blocked_site": "o site proíbe robôs nos termos de uso (libere em Fontes, se quiser assumir o risco)",
    "email_only": "a vaga só aceita currículo por e-mail",
    "no_smtp": "a vaga pede currículo por e-mail e o envio de e-mail não está configurado",
    "duplicate": "você já se candidatou a esta vaga por outra fonte",
    "other": "não foi possível concluir",
}


class ApplyUI(Protocol):
    def log(self, line: str) -> None: ...
    def ask_human(self, reason: str) -> bool: ...
    def confirm_submit(self, job: Job, fields: list[dict[str, str]], summary: str) -> bool: ...


@dataclass
class ApplyOutcome:
    status: str  # submitted | unconfirmed | blocked | failed | dry_run | closed | skipped
    reason: str = ""
    summary: str = ""
    evidence: str = ""
    final_url: str = ""
    screenshot: str = ""
    cost: float = 0.0
    steps: int = 0

    def words(self) -> str:
        why = REASONS.get(self.reason, self.reason)
        return f"{self.status} — {why}" if why else self.status


class Applier:
    def __init__(
        self,
        workspace: Workspace,
        settings: Settings,
        profile: Profile,
        tracker: Tracker,
        llm: LLM,
        ui: ApplyUI,
        browser: BrowserSession,
        hints: list[Hint],
        liveness: Callable[[str], bool] = is_closed,
    ) -> None:
        self.workspace = workspace
        self.settings = settings
        self.profile = profile
        self.tracker = tracker
        self.llm = llm
        self.ui = ui
        self.browser = browser
        self.hints = hints
        self.liveness = liveness
        self.vault = Vault(tracker, workspace.data_dir / "secret.key")

    # ------------------------------------------------------------------ a candidatura

    def apply(self, stored: StoredJob) -> ApplyOutcome:
        job = stored.job
        if stored.status in SENT:
            return ApplyOutcome("skipped", "already_applied")
        allowed = allowed_restricted_hosts(self.settings.search)
        if blocked_host(job.apply_url, allowed) or blocked_host(job.url, allowed):
            self.tracker.set_status(job.id, "blocked", REASONS["blocked_site"])
            return ApplyOutcome("blocked", "blocked_site")
        if self.tracker.already_applied_like(job):
            self.tracker.set_status(job.id, "skipped", REASONS["duplicate"])
            return ApplyOutcome("skipped", "duplicate")
        # Sites lidos pelo navegador (LinkedIn, Indeed...) não respondem bem a robôs HTTP: a IA confere na página.
        if not job.extra.get("browser_site"):
            self.ui.log(f"Conferindo se a vaga ainda está aberta: {job.apply_url}")
            if self.liveness(job.apply_url):
                self.tracker.set_status(job.id, "closed", "a página diz que a vaga foi encerrada")
                return ApplyOutcome("closed", "closed")

        documents = generate_documents(self.workspace, self.settings, self.profile, job, self.llm, log=self.ui.log)
        mode = self.settings.apply.mode
        application_id = self.tracker.start_application(
            job.id, mode, str(documents.resume_pdf), str(documents.cover_letter_pdf or "")
        )
        self.tracker.set_status(job.id, "applying")
        cost_before = self.llm.usage.cost
        self.llm.budget = cost_before + self.settings.llm.max_cost_per_application_usd
        page = None
        outcome = ApplyOutcome("failed", "other")
        driver: PageDriver | None = None
        email_to = str(job.extra.get("apply_email") or "")
        if email_to and self.settings.email.apply_by_email:
            try:
                outcome = self._send_email(job, documents, application_id, email_to, str(job.extra.get("email_subject") or ""))
                return outcome
            except Exception as error:  # noqa: BLE001
                from autowork.llm import LLMAuthError, LLMCreditError

                if isinstance(error, (LLMAuthError, LLMCreditError)):
                    raise
                outcome = ApplyOutcome("failed", "other", summary=f"{type(error).__name__}: {error}")
                return outcome
            finally:
                outcome.cost = self.llm.usage.cost - cost_before
                self.llm.budget = None
                self._record(job, application_id, outcome)
        try:
            page = self.browser.new_page()
            try:
                page.goto(job.apply_url, wait_until="domcontentloaded", timeout=45000)
            except Exception as error:  # noqa: BLE001
                outcome = ApplyOutcome("failed", "page_not_loaded", summary=str(error).split("\n")[0])
                return outcome
            context = self._context(job, documents, application_id, page.url)
            driver = PageDriver(page, context)
            live = driver
            context.on_account_created = lambda: self.tracker.set_account(
                urlsplit(live.page.url).hostname or "", self.profile.personal.email
            )
            outcome = self._fill_and_send(job, driver, documents, application_id)
            return outcome
        except Exception as error:  # noqa: BLE001 - uma vaga que falha não derruba as próximas
            from autowork.llm import LLMAuthError, LLMCreditError

            if isinstance(error, (LLMAuthError, LLMCreditError)):
                raise
            outcome = ApplyOutcome("failed", "other", summary=f"{type(error).__name__}: {error}")
            return outcome
        finally:
            outcome.cost = self.llm.usage.cost - cost_before
            self.llm.budget = None
            if driver is not None and not outcome.screenshot:
                outcome.screenshot = driver.screenshot(self.workspace.applications_dir / f"{application_id}.png")
            if page is not None:
                try:
                    page.close()
                except Exception:  # noqa: BLE001
                    pass
            self._record(job, application_id, outcome)

    def _context(self, job: Job, documents: JobDocuments, application_id: int, landed_url: str) -> ApplyContext:
        host = urlsplit(landed_url).hostname or ""
        account = self.tracker.account(host)
        secrets = {"cpf": self.profile.documents.cpf, "rg": self.profile.documents.rg}
        if self.settings.apply.allow_account_creation or account:
            secrets["account_password"] = self.vault.account_password()
        reader = MailReader(self.settings.email, imap_password(), since=datetime.now(UTC))
        interactive = self.settings.apply.interactive and not self.settings.apply.headless

        def on_answer(question: str, answer: str, kind: str) -> None:
            self.tracker.record_field(application_id, question, answer, kind)

        return ApplyContext(
            job_url=job.apply_url,
            resume_path=documents.resume_pdf,
            cover_letter_path=documents.cover_letter_pdf,
            email=self.profile.personal.email,
            secrets={key: value for key, value in secrets.items() if value},
            account_exists=account is not None,
            allow_account_creation=self.settings.apply.allow_account_creation,
            allowed_domains={base_domain(url) for url in (job.url, job.apply_url, landed_url) if url},
            ask_human=(self.ui.ask_human if interactive else (lambda reason: False)),
            get_email_code=(reader.wait_for_code if reader.configured() else None),
            on_answer=on_answer,
        )

    def _fill_and_send(self, job: Job, driver: PageDriver, documents: JobDocuments, application_id: int) -> ApplyOutcome:
        guidance = guidance_for(driver.page.url, self.hints) or guidance_for(job.apply_url, self.hints)
        agent = FormAgent(self.llm, self.settings.llm.agent_model, driver, guidance, self.settings.apply.max_steps, log=self.ui.log)
        message = self._brief(job, documents, driver)
        reached: list[dict[str, str]] = []
        refused_once = False
        for _ in range(MAX_ROUNDS):
            self.ui.log("A IA está preenchendo o formulário…")
            result = agent.run(message)
            if result.status == "already_applied":
                return ApplyOutcome("submitted", "already_applied", result.summary, evidence="A página diz que você já se candidatou.", steps=result.steps, final_url=driver.page.url)
            if result.status != "ready" and result.reason == "email_only" and "@" in result.missing and self.settings.email.apply_by_email:
                address, _, subject = result.missing.partition("|")
                return self._send_email(job, documents, application_id, address.strip(), subject.strip())
            if result.status != "ready":
                return self._blocked(result, driver)
            if self.settings.apply.mode == "dry_run":
                return ApplyOutcome("dry_run", "", result.summary, evidence="Modo teste: preenchido e não enviado.", steps=result.steps, final_url=driver.page.url)
            if self.settings.apply.mode == "review":
                fields = self.tracker.application_fields(application_id)
                if not self.ui.confirm_submit(job, fields, result.summary):
                    return ApplyOutcome("skipped", "user_declined", result.summary, steps=result.steps, final_url=driver.page.url)
            before = driver.page_state()
            self.ui.log("Enviando…")
            driver.click_submit(result.submit_ref)
            after = settle(driver.page_state, before)
            errors: list[str] = []
            try:
                errors = driver.read().errors
            except Exception:  # noqa: BLE001
                pass
            if after == before:
                errors += driver.invalid_fields()
            verdict = classify(self.llm, self.settings.llm.fast_model, before, after, errors)
            self.ui.log(f"Resultado: {verdict.outcome} — {verdict.evidence}")
            if verdict.outcome == "submitted":
                return ApplyOutcome("submitted", "", result.summary, evidence=verdict.evidence, final_url=after.get("url", ""), steps=agent.steps)
            snapshot = driver.read().render()
            if verdict.outcome == "rejected":
                if refused_once:
                    return ApplyOutcome("blocked", "refused_by_form", result.summary, evidence=verdict.evidence, final_url=after.get("url", ""), steps=agent.steps)
                refused_once = True
                message = f"O envio foi recusado pela página: {verdict.evidence}. Corrija os campos e chame finish de novo.\n\n{snapshot}"
                continue
            if verdict.outcome == "next_step" and after not in reached and after != before:
                reached.append(after)
                message = f"O clique levou à próxima etapa da candidatura. Preencha esta etapa e chame finish com o botão dela.\n\n{snapshot}"
                continue
            return ApplyOutcome("unconfirmed", "", result.summary, evidence=verdict.evidence, final_url=after.get("url", ""), steps=agent.steps)
        return ApplyOutcome("unconfirmed", "stuck", "Etapas demais depois do envio.", steps=agent.steps, final_url=driver.page.url)

    def _send_email(self, job: Job, documents: JobDocuments, application_id: int, to: str, subject_hint: str) -> ApplyOutcome:
        """Candidatura por e-mail: escreve, mostra (no modo review), envia e guarda uma cópia (.eml)."""
        settings = self.settings.email
        draft = email_apply.compose(self.llm, self.settings.llm.writer_model, self.profile, job, subject_hint, documents.cover_letter_text or "")
        sender = settings.sender_name or self.profile.name
        attachments = [path for path in (documents.resume_pdf,) if path]
        message = email_apply.build_message(settings, sender, to, draft, attachments)
        copy = self.workspace.applications_dir / f"{application_id}.eml"
        copy.write_bytes(bytes(message))
        for question, answer in (("E-mail: para", to), ("E-mail: assunto", draft.subject), ("E-mail: mensagem", draft.body),
                                 ("E-mail: anexo", ", ".join(path.name for path in attachments))):
            self.tracker.record_field(application_id, question, answer, "email")
        self.ui.log(f"Candidatura por e-mail para {to}: {draft.subject}")
        if self.settings.apply.mode == "dry_run":
            return ApplyOutcome("dry_run", "", "Candidatura por e-mail", evidence=f"Modo teste: e-mail para {to} preparado e não enviado ({copy.name}).")
        password = smtp_password()
        if not email_apply.smtp_ready(settings, password):
            return ApplyOutcome("blocked", "no_smtp", "Candidatura por e-mail", evidence=f"Configure o SMTP em Configurações, ou envie você mesmo para {to} (rascunho em {copy.name}).")
        if self.settings.apply.mode == "review":
            fields = self.tracker.application_fields(application_id)
            if not self.ui.confirm_submit(job, fields, f"Candidatura por e-mail para {to}"):
                return ApplyOutcome("skipped", "user_declined", "Candidatura por e-mail")
        email_apply.send(settings, password, message)
        return ApplyOutcome("submitted", "", "Candidatura por e-mail", evidence=f"E-mail enviado para {to} com o currículo anexo.", final_url=f"mailto:{to}")

    def _blocked(self, result: AgentResult, driver: PageDriver) -> ApplyOutcome:
        if result.reason == "closed":
            return ApplyOutcome("closed", "closed", result.summary, steps=result.steps, final_url=driver.page.url)
        summary = result.summary + (f" (campo: {result.missing})" if result.missing else "")
        return ApplyOutcome("blocked", result.reason or "other", summary, steps=result.steps, final_url=driver.page.url)

    # ------------------------------------------------------------------ o que a IA recebe

    def _brief(self, job: Job, documents: JobDocuments, driver: PageDriver) -> str:
        saved = [
            (row["question"], row["answer"]) for row in self.tracker.answers(include_unreviewed=False)
        ] + list(self.profile.extra_answers.items())
        answers = "\n".join(f"- P: {question[:200]}\n  R: {answer[:400]}" for question, answer in saved[:150]) or "(nenhuma)"
        secrets = sorted(driver.context.secrets)
        letter = documents.cover_letter_text or "(não há carta: escreva uma curta pelo perfil se um campo de texto pedir)"
        interactive = self.settings.apply.interactive and not self.settings.apply.headless
        return (
            f"# Vaga\n{job.title} — {job.company}\nLink: {job.apply_url}\nLocal: {job.location or 'não informado'}\n"
            f"Descrição (início):\n{job.description[:3500]}\n\n"
            f"# Arquivos para upload\n- resume: {documents.resume_pdf.name}\n"
            f"- cover_letter: {documents.cover_letter_pdf.name if documents.cover_letter_pdf else '(não há)'}\n\n"
            f"# Carta de apresentação (para colar em campos de texto)\n{letter}\n\n"
            f"# Perfil do candidato\n{self.profile.for_prompt()}\n"
            f"# Respostas salvas pelo candidato\n{answers}\n\n"
            f"# Dados sigilosos disponíveis via fill_secret (você não vê os valores)\n{', '.join(secrets) or 'nenhum'}\n\n"
            f"# O candidato está {'olhando o navegador e pode ajudar via ask_human' if interactive else 'AUSENTE: ask_human não funciona'}\n\n"
            f"# Página atual\n{driver.read().render()}"
        )

    # ------------------------------------------------------------------ registro

    def _record(self, job: Job, application_id: int, outcome: ApplyOutcome) -> None:
        self.tracker.finish_application(
            application_id,
            status=outcome.status,
            reason=REASONS.get(outcome.reason, outcome.reason),
            summary=outcome.summary,
            final_url=outcome.final_url,
            evidence=outcome.evidence,
            screenshot=outcome.screenshot,
            steps=outcome.steps,
            cost_usd=round(outcome.cost, 5),
        )
        job_status = {"skipped": "skipped"}.get(outcome.status, outcome.status)
        if outcome.status == "skipped" and outcome.reason == "already_applied":
            job_status = "submitted"
        self.tracker.set_status(job.id, job_status, REASONS.get(outcome.reason, outcome.reason) if outcome.reason else outcome.evidence)
        self._learn(application_id)

    def _learn(self, application_id: int) -> None:
        """O que a IA respondeu vira sugestão no banco de respostas, para você revisar (autowork respostas)."""
        personal = {normalize(str(value)) for value in self.profile.personal.model_dump().values() if value}
        personal.add(normalize(self.profile.name))
        for item in self.tracker.application_fields(application_id):
            question, answer, kind = item["question"], item["answer"], item["kind"]
            if kind in ("file", "secret", "email") or len(normalize(question)) < 4 or not answer.strip():
                continue
            if normalize(answer) in personal:
                continue
            self.tracker.set_answer(question, answer, source="agent", needs_review=True)


def screenshot_path(workspace: Workspace, application_id: int) -> Path:
    return workspace.applications_dir / f"{application_id}.png"


def describe(outcome: ApplyOutcome) -> dict[str, Any]:
    return {"status": outcome.status, "reason": REASONS.get(outcome.reason, outcome.reason), "evidence": outcome.evidence, "cost": outcome.cost}
