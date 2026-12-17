"""Gera (ou reaproveita) o currículo e a carta de uma vaga."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from autowork.config import Settings, Workspace, chromium_path
from autowork.documents.render import write_letter, write_resume
from autowork.documents.tailor import base_resume, choose_language, safe_filename, tailor_resume, write_cover_letter
from autowork.llm import LLM, LLMAuthError, LLMCreditError, LLMError
from autowork.models import Job, Profile


@dataclass
class JobDocuments:
    folder: Path
    resume_pdf: Path
    cover_letter_pdf: Path | None
    cover_letter_text: str
    language: str


def documents_folder(workspace: Workspace, job: Job) -> Path:
    return workspace.documents_dir / safe_filename(job.id.replace(":", "-"))


def existing_documents(workspace: Workspace, job: Job) -> JobDocuments | None:
    folder = documents_folder(workspace, job)
    resumes = sorted(folder.glob("Curriculo*.pdf")) + sorted(folder.glob("Resume*.pdf"))
    if not resumes:
        return None
    letters = sorted(folder.glob("Carta*.pdf")) + sorted(folder.glob("Cover Letter*.pdf"))
    texts = sorted(folder.glob("Carta*.txt")) + sorted(folder.glob("Cover Letter*.txt"))
    language = "en" if resumes[0].name.startswith("Resume") else "pt"
    return JobDocuments(folder, resumes[0], letters[0] if letters else None, texts[0].read_text(encoding="utf-8") if texts else "", language)


def generate_documents(
    workspace: Workspace,
    settings: Settings,
    profile: Profile,
    job: Job,
    llm: LLM | None,
    force: bool = False,
    log: Callable[[str], None] = lambda line: None,
) -> JobDocuments:
    if not force and (ready := existing_documents(workspace, job)):
        return ready
    folder = documents_folder(workspace, job)
    executable = chromium_path(settings)
    language = choose_language(job, settings.documents.language)
    resume = base_resume(profile, language)
    if llm and settings.documents.tailor_resume:
        try:
            log("Adaptando o currículo à vaga…")
            resume = tailor_resume(llm, settings.llm.writer_model, profile, job, language)
            if not resume.experience and profile.experience:
                # A conferência tirou tudo (a IA inventou demais): volta ao currículo do perfil.
                resume = base_resume(profile, language)
        except (LLMAuthError, LLMCreditError):
            raise
        except LLMError as error:
            log(f"Não deu para adaptar o currículo ({error}); uso o do perfil.")
    rendered = write_resume(profile, resume, folder, executable)
    letter_pdf, letter_text = None, ""
    if llm and settings.documents.cover_letter:
        try:
            log("Escrevendo a carta de apresentação…")
            letter = write_cover_letter(llm, settings.llm.writer_model, profile, job, language)
            letter_rendered = write_letter(profile, letter, job.company, job.title, folder, executable)
            letter_pdf, letter_text = letter_rendered.pdf, letter.as_text(profile.name)
        except (LLMAuthError, LLMCreditError):
            raise
        except LLMError as error:
            log(f"Não deu para escrever a carta ({error}).")
    return JobDocuments(folder, rendered.pdf, letter_pdf, letter_text, language)
