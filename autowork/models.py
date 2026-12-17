"""Os tipos de dados do Auto_work: a vaga e o perfil do candidato."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


def normalize(text: str) -> str:
    """Minúsculas, sem acentos e sem pontuação: para comparar textos de jeito tolerante."""
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"[^a-z0-9+#]+", " ", text).strip()


@dataclass
class Job:
    source: str
    external_id: str
    title: str
    company: str
    url: str
    location: str = ""
    remote: bool = False
    apply_url: str = ""
    description: str = ""
    salary: str = ""
    employment_type: str = ""
    posted_at: datetime | None = None
    # Restrição de onde o candidato pode morar, em vagas remotas ("Worldwide", "Brazil", "USA only").
    region: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Identificador estável: a fonte e o id dela, ou um hash do endereço."""
        native = self.external_id or hashlib.sha1(self.url.encode()).hexdigest()[:16]
        return f"{self.source}:{native}"

    @property
    def dedupe_key(self) -> str:
        """A mesma vaga publicada em fontes diferentes tem a mesma chave."""
        return "|".join((normalize(self.company), normalize(self.title), normalize(self.location)))

    def __post_init__(self) -> None:
        if not self.apply_url:
            self.apply_url = self.url


# ---------------------------------------------------------------------------- perfil do candidato


class Personal(BaseModel):
    full_name: str = ""
    first_name: str = ""
    last_name: str = ""
    preferred_name: str = ""
    email: str = ""
    phone: str = ""
    phone_country_code: str = "+55"
    city: str = ""
    state: str = ""
    country: str = "Brasil"
    postal_code: str = ""
    address: str = ""
    linkedin: str = ""
    github: str = ""
    portfolio: str = ""
    website: str = ""
    date_of_birth: str = ""
    nationality: str = ""
    pronouns: str = ""


class Experience(BaseModel):
    company: str
    title: str
    location: str = ""
    start: str = ""
    end: str = ""  # vazio = emprego atual
    description: str = ""
    highlights: list[str] = Field(default_factory=list)
    technologies: list[str] = Field(default_factory=list)


class Education(BaseModel):
    institution: str
    degree: str = ""
    field: str = ""
    start: str = ""
    end: str = ""
    status: str = ""  # concluído, cursando, trancado


class Language(BaseModel):
    language: str
    level: str = ""


class Certification(BaseModel):
    name: str
    issuer: str = ""
    year: str = ""


class Project(BaseModel):
    name: str
    description: str = ""
    url: str = ""
    technologies: list[str] = Field(default_factory=list)


class Preferences(BaseModel):
    desired_roles: list[str] = Field(default_factory=list)
    seniority: str = ""
    salary_expectation: str = ""  # ex.: "R$ 9.000/mês CLT" ou "USD 60k/ano"
    salary_min_monthly_brl: int | None = None
    contract_types: list[str] = Field(default_factory=lambda: ["CLT", "PJ"])
    work_modes: list[str] = Field(default_factory=lambda: ["remoto", "híbrido"])
    willing_to_relocate: bool = False
    willing_to_travel: bool = True
    notice_period: str = "Disponibilidade imediata"
    available_start: str = "Imediato"
    how_did_you_hear: str = "Site de carreiras da empresa"


class WorkAuthorization(BaseModel):
    authorized_countries: list[str] = Field(default_factory=lambda: ["Brasil"])
    requires_sponsorship: bool = False
    has_driver_license: bool = False
    driver_license_category: str = ""


class Diversity(BaseModel):
    """Opcional. Vazio = o robô escolhe "Prefiro não informar" quando houver essa opção."""

    gender: str = ""
    ethnicity: str = ""
    disability: str = ""  # PcD
    lgbtqia: str = ""
    veteran: str = ""


class Documents(BaseModel):
    """Documentos que alguns sites brasileiros exigem (ex.: CPF na Gupy). Ficam só no seu computador."""

    cpf: str = ""
    rg: str = ""


class Profile(BaseModel):
    personal: Personal = Field(default_factory=Personal)
    headline: str = ""
    summary: str = ""
    experience: list[Experience] = Field(default_factory=list)
    education: list[Education] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    languages: list[Language] = Field(default_factory=list)
    certifications: list[Certification] = Field(default_factory=list)
    projects: list[Project] = Field(default_factory=list)
    preferences: Preferences = Field(default_factory=Preferences)
    work_authorization: WorkAuthorization = Field(default_factory=WorkAuthorization)
    diversity: Diversity = Field(default_factory=Diversity)
    documents: Documents = Field(default_factory=Documents)
    # Respostas prontas para perguntas frequentes: "pergunta": "resposta".
    extra_answers: dict[str, str] = Field(default_factory=dict)

    @property
    def name(self) -> str:
        personal = self.personal
        return personal.full_name or " ".join(part for part in (personal.first_name, personal.last_name) if part)

    def years_of_experience(self, today: datetime | None = None) -> float:
        """Anos de experiência somando os períodos do currículo (sobreposições contam uma vez)."""
        today = today or datetime.now()
        spans: list[tuple[float, float]] = []
        for item in self.experience:
            start = _year_fraction(item.start)
            end = _year_fraction(item.end) if item.end and not _is_current(item.end) else today.year + (today.month - 1) / 12
            if start and end and end >= start:
                spans.append((start, end))
        spans.sort()
        total, current_start, current_end = 0.0, None, None
        for start, end in spans:
            if current_end is None or start > current_end:
                if current_end is not None and current_start is not None:
                    total += current_end - current_start
                current_start, current_end = start, end
            else:
                current_end = max(current_end, end)
        if current_end is not None and current_start is not None:
            total += current_end - current_start
        return round(total, 1)

    def for_prompt(self, include_documents: bool = False) -> str:
        """O perfil como texto para o modelo. Documentos (CPF/RG) só quando pedidos."""
        data = self.model_dump(exclude_defaults=False)
        if not include_documents:
            data.pop("documents", None)
        data["years_of_experience"] = self.years_of_experience()
        import yaml

        return yaml.safe_dump(data, allow_unicode=True, sort_keys=False)


def _is_current(text: str) -> bool:
    return normalize(text) in ("atual", "presente", "present", "current", "hoje", "now", "atualmente")


def _year_fraction(text: str) -> float | None:
    """'2021-03', '03/2021', 'mar 2021', '2021' -> 2021.17"""
    if not text:
        return None
    match = re.search(r"(19|20)\d{2}", text)
    if not match:
        return None
    year = int(match.group(0))
    month = 1
    numeric = re.search(r"(?:^|\D)(0?[1-9]|1[0-2])(?:\D|$)", text.replace(match.group(0), " "))
    if numeric:
        month = int(numeric.group(1))
    else:
        months = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
        english = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
        lowered = normalize(text)
        for index, (pt, en) in enumerate(zip(months, english)):
            if re.search(rf"\b({pt}|{en})", lowered):
                month = index + 1
                break
    return year + (month - 1) / 12
