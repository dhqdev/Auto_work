"""Cria uma pasta de trabalho de demonstração com dados FICTÍCIOS (perfil, vagas, candidaturas, respostas),
para conhecer o painel sem chave da OpenRouter e sem mexer nos seus dados.

    python scripts/demo_data.py /tmp/autowork-demo
    AUTOWORK_HOME=/tmp/autowork-demo autowork painel

Também é usado para gerar os prints do README.
"""

from __future__ import annotations

import random
import sys
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from pathlib import Path

import yaml

from autowork.config import Settings, Workspace, save_settings
from autowork.db import Tracker
from autowork.models import Job

COMPANIES = [
    ("Nimbus Tecnologia", "Campinas, SP"), ("Pedra Azul Pagamentos", "São Paulo, SP"), ("Ipê Saúde Digital", "Remoto"),
    ("Cais Logística", "Campinas, SP"), ("Lumen Educação", "Remoto"), ("Rio Claro Varejo", "Valinhos, SP"),
    ("Orvalho Fintech", "São Paulo, SP"), ("Trilha Mobilidade", "Remoto"), ("Aurora Dados", "Campinas, SP"),
    ("Jacarandá Seguros", "São Paulo, SP"), ("Caju Energia", "Remoto"), ("Serra Verde Agro", "Paulínia, SP"),
]
TITLES = [
    "Desenvolvedor(a) Python Pleno", "Engenheira(o) de Software Back-end", "Desenvolvedor(a) Django",
    "Analista de Sistemas Python", "Engenheiro(a) de Dados Jr/Pleno", "Desenvolvedor(a) FastAPI",
    "Back-end Developer (Python)", "Desenvolvedor(a) Full Stack Python/React", "Software Engineer - Payments",
    "Analista Desenvolvedor(a) Pleno", "Desenvolvedor(a) Python - Automação", "Python Developer (Remote, LATAM)",
]
SOURCES = ["gupy", "gupy", "gupy", "linkedin", "indeed", "empregacampinas", "remotive", "greenhouse", "vagascom", "lever"]
REASONS = [
    "5 anos de Python e Django, como a vaga pede",
    "Experiência com pagamentos e conciliação",
    "PostgreSQL, Redis e AWS no dia a dia",
    "Mora em Campinas/SP, perto do escritório",
    "Inglês avançado para time internacional",
]
MISSING = ["Kubernetes em produção", "Experiência com Go", "Liderança técnica formal", "Certificação AWS"]
QUESTIONS = [
    ("Pretensão salarial", "R$ 9.000/mês CLT"),
    ("Quantos anos de experiência com Python?", "5"),
    ("Você tem disponibilidade para trabalho híbrido em Campinas?", "Sim"),
    ("Por que você quer trabalhar na empresa?", "Gosto do produto e do desafio de escala em pagamentos; tenho 5 anos construindo APIs Python nessa área."),
    ("Nível de inglês", "Avançado"),
    ("Como ficou sabendo da vaga?", "Site de carreiras da empresa"),
]


def build(root: Path) -> None:
    root.mkdir(parents=True, exist_ok=True)
    workspace = Workspace(root)
    profile = yaml.safe_load((files("autowork") / "templates" / "profile.example.yaml").read_text(encoding="utf-8"))
    profile["personal"]["city"] = "Campinas"
    workspace.profile_file.write_text(yaml.safe_dump(profile, allow_unicode=True, sort_keys=False), encoding="utf-8")
    settings = Settings()
    settings.search.keywords = ["desenvolvedor python", "python developer", "engenheiro de software"]
    settings.search.locations = ["Campinas", "São Paulo"]
    settings.search.exclude_keywords = ["estágio", "estagiário"]
    settings.search.sources["greenhouse"].enabled = True
    settings.search.sources["greenhouse"].companies = ["nimbus", "orvalho"]
    settings.search.sites["empregacampinas"].enabled = True
    settings.search.sites["linkedin"].accept_terms_risk = True
    settings.search.sites["linkedin"].enabled = True
    settings.monitor.enabled = True
    settings.monitor.interval_minutes = 180
    settings.monitor.apply = True
    settings.email.address = "maria@example.com"
    settings.email.smtp_host = "smtp.example.com"
    save_settings(workspace.config_file, settings)

    tracker = Tracker(workspace.db_file)
    rng = random.Random(7)
    now = datetime.now(UTC)
    plan = (
        ["submitted"] * 9 + ["unconfirmed"] * 2 + ["approved"] * 4 + ["scored"] * 8 + ["new"] * 5
        + ["blocked"] * 2 + ["dry_run"] * 1 + ["skipped"] * 3 + ["filtered"] * 6 + ["closed"]
    )
    for index, status in enumerate(plan):
        company, location = COMPANIES[index % len(COMPANIES)]
        title = TITLES[(index * 5 + index // len(COMPANIES)) % len(TITLES)]
        source = SOURCES[index % len(SOURCES)]
        remote = location == "Remoto"
        job = Job(
            source=source,
            external_id=str(1000 + index),
            title=title,
            company=company,
            url=f"https://example.com/vagas/{source}/{1000 + index}",
            location="" if remote else location,
            remote=remote,
            region="Brasil" if remote else "",
            salary=rng.choice(["", "R$ 8.000 a R$ 11.000", "A combinar", "R$ 10.500"]),
            description=(
                f"A {company} procura {title} para o time de produto.\n\nResponsabilidades\n- Desenvolver e manter APIs em Python\n"
                "- Participar de code reviews e do desenho da arquitetura\n- Cuidar de testes, observabilidade e performance\n\n"
                "Requisitos\n- Python, Django ou FastAPI\n- PostgreSQL\n- Git e boas práticas de testes\n\nDiferenciais\n- AWS, Docker, Redis\n- Inglês\n\n"
                "Benefícios: VR, plano de saúde, home office flexível."
            ),
            extra={"site": source, **({"apply_email": "rh@example.com"} if source == "empregacampinas" else {})},
        )
        tracker.upsert_job(job)
        found = now - timedelta(days=rng.randint(0, 27), hours=rng.randint(0, 20))
        if status not in ("new", "filtered"):
            score = rng.randint(70, 96) if status in ("submitted", "unconfirmed", "approved", "dry_run") else rng.randint(48, 92)
            tracker.set_score(job.id, score, {
                "reasons": rng.sample(REASONS, 3),
                "missing": rng.sample(MISSING, rng.randint(0, 2)),
                "verdict": "Vale se candidatar" if score >= 65 else "Combina em parte",
            })
        reason = {"filtered": "título não bate com as palavras-chave", "blocked": "um CAPTCHA precisa de você", "skipped": "ignorada por você"}.get(status, "")
        tracker.set_status(job.id, status if status != "unconfirmed" else "unconfirmed", reason)
        tracker.db.execute("UPDATE jobs SET found_at = ? WHERE id = ?", (found.isoformat(timespec="seconds"), job.id))
        if status in ("submitted", "unconfirmed", "blocked", "dry_run"):
            mode = "dry_run" if status == "dry_run" else rng.choice(["review", "auto"])
            application = tracker.start_application(job.id, mode)
            for question, answer in rng.sample(QUESTIONS, 4):
                tracker.record_field(application, question, answer, "text")
            started = min(now, found + timedelta(hours=rng.randint(2, 40)))
            evidence = {
                "submitted": "A página mostrou: \"Sua candidatura foi enviada com sucesso!\"",
                "unconfirmed": "Enviado; a página não mostrou confirmação clara.",
                "blocked": "Um CAPTCHA apareceu e ninguém estava olhando.",
                "dry_run": "Modo teste: preenchido e não enviado.",
            }[status]
            tracker.finish_application(
                application, status=status, reason=reason, summary="Preencheu dados pessoais, currículo e 4 perguntas.",
                final_url=job.url, evidence=evidence, steps=rng.randint(14, 48), cost_usd=round(rng.uniform(0.01, 0.06), 4),
            )
            tracker.db.execute("UPDATE applications SET started_at = ? WHERE id = ?", (started.isoformat(timespec="seconds"), application))
    tracker.db.commit()
    tracker.set_answer("Você aceita trabalhar no modelo híbrido em Campinas?", "Sim, moro em Campinas.", source="user")
    tracker.set_answer("Qual sua pretensão salarial (CLT)?", "R$ 9.000 por mês", source="user")
    tracker.set_answer("Tem experiência com Kubernetes?", "Não em produção; uso Docker no dia a dia.", source="agent", needs_review=True)
    tracker.set_answer("Disponibilidade para início", "Imediata", source="agent", needs_review=True)
    tracker.set_value("monitor:last_run", (datetime.now().astimezone() - timedelta(minutes=47)).isoformat(timespec="seconds"))
    tracker.set_value("connected:linkedin", (datetime.now().astimezone() - timedelta(days=2)).isoformat(timespec="seconds"))
    tracker.close()
    print(f"Demonstração criada em {workspace.root}")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "autowork-demo"))
