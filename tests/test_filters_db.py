from datetime import UTC, datetime, timedelta

from autowork.config import SearchSettings
from autowork.db import Tracker
from autowork.filters import judge, region_accepts
from autowork.models import Job, Profile


def job(**values) -> Job:
    base = {"source": "test", "external_id": "1", "title": "Desenvolvedor Python Pleno", "company": "Acme", "url": "https://acme.gupy.io/jobs/1",
            "location": "São Paulo, SP", "posted_at": datetime.now(UTC) - timedelta(days=2)}
    base.update(values)
    return Job(**base)


SETTINGS = SearchSettings(keywords=["python", "backend"], locations=["São Paulo"], exclude_keywords=["estágio", "senior"], max_age_days=21)


def test_filters():
    assert judge(job(), SETTINGS).keep
    assert not judge(job(title="Estágio em Python"), SETTINGS).keep
    assert not judge(job(title="Senior Python Engineer"), SETTINGS).keep
    assert not judge(job(title="Contador"), SETTINGS).keep
    assert not judge(job(location="Recife, PE"), SETTINGS).keep
    assert not judge(job(posted_at=datetime.now(UTC) - timedelta(days=40)), SETTINGS).keep
    assert not judge(job(url="https://www.linkedin.com/jobs/view/1"), SETTINGS).keep
    assert judge(job(location="Remoto", remote=True, region="Brazil"), SETTINGS).keep
    assert not judge(job(location="Remoto", remote=True, region="USA only"), SETTINGS).keep
    # Fonte que buscou no servidor: aceita se a palavra está na descrição.
    searched = job(title="Engenheiro de Software", description="Trabalhar com Python e Django", extra={"server_side_search": True})
    assert judge(searched, SETTINGS).keep


def test_region():
    assert region_accepts("", "Brasil")
    assert region_accepts("LATAM", "Brasil")
    assert not region_accepts("Europe only", "Brasil")


def test_tracker_dedupes_and_tracks(tmp_path):
    tracker = Tracker(tmp_path / "t.db")
    first = job()
    assert tracker.upsert_job(first)
    assert not tracker.upsert_job(first)  # a mesma vaga
    copy = job(source="other", external_id="9", url="https://other.com/9")
    assert not tracker.upsert_job(copy)  # mesma empresa, título e local por outra fonte
    tracker.set_score(first.id, 82, {"reasons": ["ok"]})
    tracker.set_status(first.id, "approved")
    assert [stored.id for stored in tracker.jobs(("approved",))] == [first.id]
    application = tracker.start_application(first.id, "auto")
    tracker.record_field(application, "Pretensão salarial", "R$ 10.000")
    tracker.record_field(application, "Pretensão salarial", "R$ 11.000")
    tracker.finish_application(application, status="submitted", evidence="Obrigado")
    tracker.set_status(first.id, "submitted")
    assert tracker.application_fields(application) == [{"question": "Pretensão salarial", "answer": "R$ 11.000", "kind": ""}]
    assert tracker.already_applied_like(copy)
    assert tracker.sent_today() == 1
    assert tracker.find("test:1").job.title == first.title
    csv_path = tmp_path / "c.csv"
    assert tracker.export_csv(csv_path) == 1
    assert "Obrigado" in csv_path.read_text(encoding="utf-8-sig")


def test_answer_bank_keeps_user_answers(tmp_path):
    tracker = Tracker(tmp_path / "t.db")
    tracker.set_answer("Qual sua pretensão salarial?", "R$ 10.000", source="user")
    tracker.set_answer("Qual sua pretensão salarial ?", "R$ 2", source="agent", needs_review=True)
    rows = tracker.answers()
    assert len(rows) == 1 and rows[0]["answer"] == "R$ 10.000" and rows[0]["uses"] == 2
    tracker.set_answer("Tem CNH?", "Sim", source="agent", needs_review=True)
    assert len(tracker.answers(include_unreviewed=False)) == 1
    key = next(row["key"] for row in tracker.answers() if row["needs_review"])
    tracker.review_answer(key, "Sim, categoria B")
    assert len(tracker.answers(include_unreviewed=False)) == 2


def test_years_of_experience():
    profile = Profile.model_validate({"experience": [
        {"company": "A", "title": "Dev", "start": "2020-01", "end": "2022-01"},
        {"company": "B", "title": "Dev", "start": "2021-01", "end": "2023-01"},
    ]})
    assert profile.years_of_experience() == 3.0
