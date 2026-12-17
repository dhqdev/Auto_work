"""Testes com um Chromium de verdade, em formulários locais: leitura da página, ferramentas, agente
e a candidatura inteira (com um "modelo" de regras no lugar da IA)."""

from __future__ import annotations

import pytest

from autowork.apply.browser import BrowserSession
from autowork.apply.hints import load_hints
from autowork.apply.runner import Applier
from autowork.apply.tools import ApplyContext, PageDriver
from autowork.config import Settings, Workspace
from autowork.db import Tracker
from autowork.models import Job, Profile
from tests.fakes import RuleAgentLLM

pytestmark = pytest.mark.browser

PROFILE = Profile.model_validate({
    "personal": {"full_name": "Maria da Silva", "first_name": "Maria", "last_name": "da Silva", "email": "maria@example.com",
                 "phone": "11912345678", "city": "São Paulo", "state": "SP", "country": "Brasil"},
    "headline": "Desenvolvedora Python",
    "experience": [{"company": "Empresa Exemplo", "title": "Desenvolvedora Python", "start": "2020-01", "highlights": ["Criei APIs em Django"]}],
    "education": [{"institution": "Universidade Exemplo", "degree": "Bacharelado", "field": "Computação"}],
    "skills": ["Python", "Django"],
    "preferences": {"salary_expectation": "R$ 10.000"},
})


class SilentUI:
    def __init__(self, confirm: bool = True) -> None:
        self.lines: list[str] = []
        self.confirm = confirm
        self.confirmed_fields: list[dict[str, str]] = []

    def log(self, line: str) -> None:
        self.lines.append(line)

    def ask_human(self, reason: str) -> bool:
        return False

    def confirm_submit(self, job, fields, summary) -> bool:
        self.confirmed_fields = fields
        return self.confirm


@pytest.fixture()
def browser(tmp_path, chromium_path):
    with BrowserSession(tmp_path / "profile", headless=True, executable_path=chromium_path) as session:
        yield session


def settings(chromium_path: str, mode: str = "auto") -> Settings:
    value = Settings()
    value.apply.mode = mode
    value.apply.headless = True
    value.apply.delay_between_applications_s = (0, 0)
    value.documents.tailor_resume = False
    value.documents.cover_letter = False
    value.browser.executable_path = chromium_path
    return value


SIMPLE_RULES = [
    (r"first name", "fill", "Maria"),
    (r"last name", "fill", "da Silva"),
    (r"^email", "fill", "maria@example.com"),
    (r"^phone", "fill", "11912345678"),
    (r"country", "select_option", "Brazil"),
    (r"authorized to work", "radio", "Yes"),
    (r"resume", "upload", "resume"),
    (r"why do you want", "fill", "Porque a Acme constrói APIs em Python, como eu faço há 5 anos."),
    (r"privacy", "set_checked", True),
]


def test_snapshot_reads_labels_groups_and_files(form_server, browser):
    page = browser.new_page()
    page.goto(f"{form_server}/simple.html")
    driver = PageDriver(page, ApplyContext(job_url="", resume_path=None, cover_letter_path=None, email=""))
    snapshot = driver.read()
    kinds = {field.label: field.kind for field in snapshot.fields}
    assert kinds["First Name *"] == "text"
    assert kinds["Country *"] == "select"
    assert kinds["Resume/CV *"] == "file"
    group = next(field for field in snapshot.fields if field.kind == "radio-group")
    assert group.label.startswith("Are you legally authorized")
    assert [choice["label"] for choice in group.choices] == ["Yes", "No"]
    assert any(button["label"] == "Submit application" for button in snapshot.buttons)
    text = snapshot.render()
    assert "opções: Select... | United States | Brazil | Portugal" in text
    # As referências não mudam entre leituras.
    assert [field.ref for field in driver.read().fields] == [field.ref for field in snapshot.fields]


def test_custom_widgets_and_iframe(form_server, browser):
    page = browser.new_page()
    page.goto(f"{form_server}/custom.html")
    answers = []
    driver = PageDriver(page, ApplyContext(job_url="", resume_path=None, cover_letter_path=None, email="",
                                           on_answer=lambda q, a, k: answers.append((q, a))), sleep=lambda s: None)
    snapshot = driver.read()
    combo = next(field for field in snapshot.fields if field.kind == "combobox")
    assert combo.label == "Location *"
    result = driver.run("select_option", {"ref": combo.ref, "option": "São Paulo"})
    assert "São Paulo, Brazil" in result, result
    assert page.inner_text("#loc") == "São Paulo, Brazil"
    group = next(field for field in snapshot.fields if field.kind == "radio-group")
    assert group.label == "Do you need visa sponsorship?"
    result = driver.run("select_option", {"ref": group.ref, "option": "No"})
    assert "OK" in result and page.get_attribute("#r-no", "aria-checked") == "true"
    framed = next(field for field in driver.read().fields if field.label == "GitHub profile")
    assert framed.ref.startswith("f1e")
    assert driver.run("fill", {"ref": framed.ref, "text": "https://github.com/maria"}).startswith("OK")
    assert page.frame_locator("#frame").locator("#gh").input_value() == "https://github.com/maria"
    assert ("Location *", "São Paulo, Brazil") in answers


def test_full_application_auto_mode(form_server, browser, tmp_path, chromium_path):
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    job = Job(source="test", external_id="simple", title="Backend Engineer", company="Acme", url=f"{form_server}/simple.html")
    tracker.upsert_job(job)
    tracker.set_status(job.id, "approved")
    rules = [(pattern, "set_checked" if tool == "radio" else tool, value) for pattern, tool, value in SIMPLE_RULES]
    llm = RuleAgentLLM(rules, submit=r"submit application")
    ui = SilentUI()
    applier = Applier(workspace, settings(chromium_path, "auto"), PROFILE, tracker, llm, ui, browser, load_hints(), liveness=lambda url: False)
    outcome = applier.apply(tracker.get(job.id))
    assert outcome.status == "submitted", (outcome, ui.lines)
    assert "Thank you for applying" in outcome.evidence
    stored = tracker.get(job.id)
    assert stored.status == "submitted"
    application = tracker.applications(job.id)[0]
    assert application["status"] == "submitted" and application["cost_usd"] > 0
    fields = {field["question"]: field["answer"] for field in tracker.application_fields(application["id"])}
    assert fields["First Name *"] == "Maria"
    assert fields["Country *"] == "Brazil"
    assert fields["Resume/CV *"].endswith(".pdf")
    # O que a IA respondeu vira sugestão no banco de respostas, mas dados pessoais não.
    learned = {row["question"]: row for row in tracker.answers()}
    assert "Why do you want to work at Acme? *" in learned and learned["Why do you want to work at Acme? *"]["needs_review"]
    assert "First Name *" not in learned
    assert (workspace.applications_dir / f"{application['id']}.png").is_file()


def test_review_mode_asks_and_respects_no(form_server, browser, tmp_path, chromium_path):
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    job = Job(source="test", external_id="review", title="Backend Engineer", company="Acme Review", url=f"{form_server}/simple.html")
    tracker.upsert_job(job)
    rules = [(pattern, "set_checked" if tool == "radio" else tool, value) for pattern, tool, value in SIMPLE_RULES]
    ui = SilentUI(confirm=False)
    applier = Applier(workspace, settings(chromium_path, "review"), PROFILE, tracker, RuleAgentLLM(rules, submit=r"submit application"), ui, browser, load_hints(), liveness=lambda url: False)
    outcome = applier.apply(tracker.get(job.id))
    assert outcome.status == "skipped" and outcome.reason == "user_declined"
    assert any(field["question"] == "Country *" for field in ui.confirmed_fields)
    assert tracker.get(job.id).status == "skipped"


def test_dry_run_never_submits(form_server, browser, tmp_path, chromium_path):
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    job = Job(source="test", external_id="dry", title="Backend Engineer", company="Acme Dry", url=f"{form_server}/simple.html")
    tracker.upsert_job(job)
    rules = [(pattern, "set_checked" if tool == "radio" else tool, value) for pattern, tool, value in SIMPLE_RULES]
    applier = Applier(workspace, settings(chromium_path, "dry_run"), PROFILE, tracker, RuleAgentLLM(rules, submit=r"submit application"), SilentUI(), browser, load_hints(), liveness=lambda url: False)
    outcome = applier.apply(tracker.get(job.id))
    assert outcome.status == "dry_run"
    assert tracker.get(job.id).status == "dry_run"


def test_multi_step_form(form_server, browser, tmp_path, chromium_path):
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    job = Job(source="test", external_id="steps", title="Desenvolvedor Python", company="Empresa Teste", url=f"{form_server}/steps.html")
    tracker.upsert_job(job)
    rules = [
        (r"nome completo", "fill", "Maria da Silva"),
        (r"e-mail", "fill", "maria@example.com"),
        (r"anos de experi", "select_option", "3 a 5 anos"),
        (r"pretens", "fill", "R$ 10.000"),
    ]
    llm = RuleAgentLLM(rules, submit=r"enviar candidatura", next_button=r"pr[óo]ximo")
    applier = Applier(workspace, settings(chromium_path, "auto"), PROFILE, tracker, llm, SilentUI(), browser, load_hints(), liveness=lambda url: False)
    outcome = applier.apply(tracker.get(job.id))
    assert outcome.status == "submitted", outcome
    assert "enviada com sucesso" in outcome.evidence.lower()


def test_rejected_submission_is_not_reported_as_sent(form_server, browser, tmp_path, chromium_path):
    workspace = Workspace(tmp_path)
    tracker = Tracker(workspace.db_file)
    job = Job(source="test", external_id="incomplete", title="Backend Engineer", company="Acme Incomplete", url=f"{form_server}/simple.html")
    tracker.upsert_job(job)
    # Só o nome: a página recusa o envio.
    llm = RuleAgentLLM([(r"first name", "fill", "Maria")], submit=r"submit application", outcome="rejected")
    applier = Applier(workspace, settings(chromium_path, "auto"), PROFILE, tracker, llm, SilentUI(), browser, load_hints(), liveness=lambda url: False)
    outcome = applier.apply(tracker.get(job.id))
    assert outcome.status == "blocked" and outcome.reason == "refused_by_form", outcome
    assert tracker.get(job.id).status == "blocked"


def test_documents_render_to_pdf(tmp_path, chromium_path):
    from pypdf import PdfReader

    from autowork.documents.generate import generate_documents

    workspace = Workspace(tmp_path)
    job = Job(source="test", external_id="doc", title="Python Developer", company="Acme", url="https://example.com/job",
              description="We are looking for a Python developer with Django experience. Requirements: Python, Django.")
    documents = generate_documents(workspace, settings(chromium_path), PROFILE, job, llm=None)
    text = "".join(page.extract_text() for page in PdfReader(documents.resume_pdf).pages)
    assert documents.resume_pdf.name == "Resume - Maria da Silva.pdf"  # vaga em inglês: currículo em inglês
    assert "Maria da Silva" in text and "Empresa Exemplo" in text and "EXPERIENCE" in text.upper()
    # Texto limpo para os sistemas de triagem (ATS): nada de caracteres de uso privado no lugar de traços e ligaduras.
    assert not any("\ue000" <= char <= "\uf8ff" for char in text), repr(text)
