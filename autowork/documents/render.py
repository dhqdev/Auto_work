"""De conteúdo a PDF: HTML com Jinja2, impresso em PDF pelo próprio Chromium do Playwright."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from jinja2 import Environment, PackageLoader, select_autoescape

from autowork.documents.tailor import CoverLetter, TailoredResume, safe_filename, today_text
from autowork.models import Profile

LABELS = {
    "pt": {
        "summary": "Resumo", "skills": "Habilidades", "experience": "Experiência profissional", "projects": "Projetos",
        "education": "Formação", "certifications": "Certificações", "languages": "Idiomas",
    },
    "en": {
        "summary": "Summary", "skills": "Skills", "experience": "Experience", "projects": "Projects",
        "education": "Education", "certifications": "Certifications", "languages": "Languages",
    },
}

_env = Environment(loader=PackageLoader("autowork.documents", "templates"), autoescape=select_autoescape(["html", "j2"]))


@dataclass
class Rendered:
    pdf: Path
    html: Path
    text: Path | None = None


def contact_parts(profile: Profile) -> list[str]:
    personal = profile.personal
    place = ", ".join(part for part in (personal.city, personal.state) if part)
    links = [_short(url) for url in (personal.linkedin, personal.github, personal.portfolio or personal.website) if url]
    return [part for part in (personal.email, personal.phone, place, *links) if part]


def _short(url: str) -> str:
    return url.replace("https://", "").replace("http://", "").replace("www.", "").rstrip("/")


def resume_html(profile: Profile, resume: TailoredResume) -> str:
    return _env.get_template("resume.html.j2").render(
        name=profile.name, resume=resume, contact=contact_parts(profile), labels=LABELS.get(resume.language, LABELS["pt"])
    )


def letter_html(profile: Profile, letter: CoverLetter, company: str, role: str) -> str:
    return _env.get_template("cover_letter.html.j2").render(
        name=profile.name, letter=letter, contact=contact_parts(profile), company=company, role=role, date=today_text(letter.language)
    )


def html_to_pdf(html: str, pdf: Path, executable_path: str = "") -> Path:
    """Imprime o HTML em PDF (A4) com o Chromium do Playwright, sem abrir janela.

    Roda numa thread própria: assim funciona mesmo com o navegador das candidaturas já aberto
    (a API síncrona do Playwright não aceita duas instâncias na mesma thread)."""
    from concurrent.futures import ThreadPoolExecutor

    pdf.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pool.submit(_print_pdf, html, pdf, executable_path).result()
    return pdf


def _print_pdf(html: str, pdf: Path, executable_path: str) -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, executable_path=executable_path or None)
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            page.pdf(path=str(pdf), format="A4", print_background=True, prefer_css_page_size=True)
        finally:
            browser.close()


def write_resume(profile: Profile, resume: TailoredResume, folder: Path, executable_path: str = "") -> Rendered:
    html = resume_html(profile, resume)
    word = "Resume" if resume.language == "en" else "Curriculo"
    base = folder / safe_filename(f"{word} - {profile.name}")
    html_path = base.with_suffix(".html")
    folder.mkdir(parents=True, exist_ok=True)
    html_path.write_text(html, encoding="utf-8")
    return Rendered(pdf=html_to_pdf(html, base.with_suffix(".pdf"), executable_path), html=html_path)


def write_letter(profile: Profile, letter: CoverLetter, company: str, role: str, folder: Path, executable_path: str = "") -> Rendered:
    html = letter_html(profile, letter, company, role)
    word = "Cover Letter" if letter.language == "en" else "Carta de Apresentacao"
    base = folder / safe_filename(f"{word} - {profile.name}")
    folder.mkdir(parents=True, exist_ok=True)
    html_path = base.with_suffix(".html")
    html_path.write_text(html, encoding="utf-8")
    text_path = base.with_suffix(".txt")
    text_path.write_text(letter.as_text(profile.name), encoding="utf-8")
    return Rendered(pdf=html_to_pdf(html, base.with_suffix(".pdf"), executable_path), html=html_path, text=text_path)
