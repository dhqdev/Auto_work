"""O rastreador: tudo o que o Auto_work sabe sobre vagas e candidaturas, num arquivo SQLite."""

from __future__ import annotations

import csv
import json
import sqlite3
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from autowork.models import Job, normalize

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    external_id TEXT NOT NULL,
    title TEXT NOT NULL,
    company TEXT NOT NULL,
    location TEXT NOT NULL DEFAULT '',
    remote INTEGER NOT NULL DEFAULT 0,
    region TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL,
    apply_url TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    salary TEXT NOT NULL DEFAULT '',
    employment_type TEXT NOT NULL DEFAULT '',
    posted_at TEXT,
    found_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'new',
    status_reason TEXT NOT NULL DEFAULT '',
    score INTEGER,
    score_details TEXT,
    dedupe_key TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    extra TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS jobs_status ON jobs (status);
CREATE INDEX IF NOT EXISTS jobs_dedupe ON jobs (dedupe_key);

CREATE TABLE IF NOT EXISTS applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL REFERENCES jobs (id),
    started_at TEXT NOT NULL,
    finished_at TEXT,
    mode TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'running',
    reason TEXT NOT NULL DEFAULT '',
    summary TEXT NOT NULL DEFAULT '',
    final_url TEXT NOT NULL DEFAULT '',
    evidence TEXT NOT NULL DEFAULT '',
    screenshot TEXT NOT NULL DEFAULT '',
    resume_path TEXT NOT NULL DEFAULT '',
    cover_letter_path TEXT NOT NULL DEFAULT '',
    steps INTEGER NOT NULL DEFAULT 0,
    cost_usd REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS application_fields (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    application_id INTEGER NOT NULL REFERENCES applications (id),
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT '',
    at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS answers (
    key TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    source TEXT NOT NULL,
    needs_review INTEGER NOT NULL DEFAULT 0,
    uses INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS accounts (
    host TEXT PRIMARY KEY,
    email TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT,
    at TEXT NOT NULL,
    kind TEXT NOT NULL,
    message TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS kv (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

# O ciclo de vida de uma vaga.
STATUS_LABELS = {
    "new": "nova",
    "filtered": "descartada pelo filtro",
    "scored": "avaliada",
    "approved": "aprovada (na fila)",
    "skipped": "ignorada",
    "applying": "candidatando",
    "submitted": "enviada ✓",
    "unconfirmed": "enviada, sem confirmação",
    "blocked": "bloqueada",
    "failed": "falhou",
    "dry_run": "teste (não enviada)",
    "closed": "vaga encerrada",
}
SENT = ("submitted", "unconfirmed")
# Uma vaga já tentada nunca volta a "nova" numa nova busca.
TOUCHED = ("approved", "skipped", "applying", "submitted", "unconfirmed", "blocked", "failed", "dry_run", "closed")


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class StoredJob:
    job: Job
    status: str
    status_reason: str
    score: int | None
    score_details: dict[str, Any]
    found_at: str
    notes: str

    @property
    def id(self) -> str:
        return self.job.id


class Tracker:
    """Cada thread (painel, robô, monitor) usa a sua própria conexão com o mesmo arquivo."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self._lock = threading.Lock()
        db = self.db
        db.executescript(SCHEMA)
        columns = {row[1] for row in db.execute("PRAGMA table_info(jobs)")}
        if "extra" not in columns:  # bancos da versão 0.1
            db.execute("ALTER TABLE jobs ADD COLUMN extra TEXT NOT NULL DEFAULT '{}'")
        db.commit()

    @property
    def db(self) -> sqlite3.Connection:
        connection = getattr(self._local, "connection", None)
        if connection is None:
            connection = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA busy_timeout=30000")
            self._local.connection = connection
            with self._lock:
                self._connections.append(connection)
        return connection

    def close(self) -> None:
        with self._lock:
            for connection in self._connections:
                try:
                    connection.close()
                except sqlite3.ProgrammingError:
                    pass
            self._connections.clear()
        self._local = threading.local()

    # ------------------------------------------------------------------ vagas

    def upsert_job(self, job: Job) -> bool:
        """Guarda a vaga. True se ela é nova (nem ela nem uma cópia dela de outra fonte estavam aqui)."""
        existing = self.db.execute("SELECT id FROM jobs WHERE id = ?", (job.id,)).fetchone()
        stamp = now()
        if existing:
            self.db.execute(
                "UPDATE jobs SET title=?, company=?, location=?, remote=?, region=?, url=?, apply_url=?, description=?, "
                "salary=?, employment_type=?, posted_at=?, updated_at=?, extra=? WHERE id=?",
                (
                    job.title, job.company, job.location, int(job.remote), job.region, job.url, job.apply_url,
                    job.description or "", job.salary, job.employment_type, _iso(job.posted_at), stamp, _extra(job), job.id,
                ),
            )
            self.db.commit()
            return False
        duplicate = self.db.execute("SELECT id FROM jobs WHERE dedupe_key = ? LIMIT 1", (job.dedupe_key,)).fetchone()
        if duplicate:
            return False
        self.db.execute(
            "INSERT INTO jobs (id, source, external_id, title, company, location, remote, region, url, apply_url, description, "
            "salary, employment_type, posted_at, found_at, updated_at, dedupe_key, extra) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                job.id, job.source, job.external_id, job.title, job.company, job.location, int(job.remote), job.region,
                job.url, job.apply_url, job.description or "", job.salary, job.employment_type, _iso(job.posted_at),
                stamp, stamp, job.dedupe_key, _extra(job),
            ),
        )
        self.db.commit()
        return True

    def has_job(self, job_id: str) -> bool:
        return self.db.execute("SELECT 1 FROM jobs WHERE id = ?", (job_id,)).fetchone() is not None

    def get(self, job_id: str) -> StoredJob | None:
        row = self.db.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return _stored(row) if row else None

    def find(self, prefix: str) -> StoredJob | None:
        """Uma vaga pelo id completo ou por um pedaço único dele (o que a lista mostra)."""
        exact = self.get(prefix)
        if exact:
            return exact
        rows = self.db.execute("SELECT * FROM jobs WHERE id LIKE ? LIMIT 2", (f"%{prefix}%",)).fetchall()
        return _stored(rows[0]) if len(rows) == 1 else None

    def jobs(self, statuses: tuple[str, ...] | None = None, order: str = "score", limit: int | None = None) -> list[StoredJob]:
        query = "SELECT * FROM jobs"
        params: list[Any] = []
        if statuses:
            query += f" WHERE status IN ({','.join('?' for _ in statuses)})"
            params += list(statuses)
        query += " ORDER BY score IS NULL, score DESC, found_at DESC" if order == "score" else " ORDER BY found_at DESC"
        if limit:
            query += " LIMIT ?"
            params.append(limit)
        return [_stored(row) for row in self.db.execute(query, params).fetchall()]

    def search_jobs(
        self,
        statuses: tuple[str, ...] | None = None,
        text: str = "",
        source: str = "",
        min_score: int | None = None,
        limit: int = 50,
        offset: int = 0,
        order: str = "score",
    ) -> tuple[list[StoredJob], int]:
        """Vagas para o painel: filtro por status, texto, fonte e nota, com paginação."""
        where: list[str] = []
        params: list[Any] = []
        if statuses:
            where.append(f"status IN ({','.join('?' for _ in statuses)})")
            params += list(statuses)
        if text:
            where.append("(title LIKE ? OR company LIKE ? OR location LIKE ?)")
            params += [f"%{text}%"] * 3
        if source:
            where.append("source = ?")
            params.append(source)
        if min_score is not None:
            where.append("score >= ?")
            params.append(min_score)
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        total = int(self.db.execute(f"SELECT count(*) FROM jobs{clause}", params).fetchone()[0])
        ordering = {
            "score": "score IS NULL, score DESC, found_at DESC",
            "recent": "found_at DESC",
            "updated": "updated_at DESC",
        }.get(order, "score IS NULL, score DESC, found_at DESC")
        rows = self.db.execute(f"SELECT * FROM jobs{clause} ORDER BY {ordering} LIMIT ? OFFSET ?", [*params, limit, offset]).fetchall()
        return [_stored(row) for row in rows], total

    def sources(self) -> dict[str, int]:
        return {row[0]: row[1] for row in self.db.execute("SELECT source, count(*) FROM jobs GROUP BY source ORDER BY 2 DESC")}

    def daily(self, days: int = 30) -> list[dict[str, Any]]:
        """Por dia (UTC): vagas encontradas e candidaturas enviadas nos últimos `days` dias."""
        since = (datetime.now(UTC) - timedelta(days=days - 1)).date()
        found = {row[0]: row[1] for row in self.db.execute(
            "SELECT substr(found_at, 1, 10), count(*) FROM jobs WHERE found_at >= ? GROUP BY 1", (since.isoformat(),))}
        sent = {row[0]: row[1] for row in self.db.execute(
            "SELECT substr(started_at, 1, 10), count(*) FROM applications WHERE started_at >= ? AND status IN ('submitted','unconfirmed') GROUP BY 1",
            (since.isoformat(),))}
        result = []
        for offset in range(days):
            day = (since + timedelta(days=offset)).isoformat()
            result.append({"day": day, "found": found.get(day, 0), "sent": sent.get(day, 0)})
        return result

    def set_status(self, job_id: str, status: str, reason: str = "") -> None:
        if status not in STATUS_LABELS:
            raise ValueError(f"status desconhecido: {status}")
        self.db.execute("UPDATE jobs SET status = ?, status_reason = ?, updated_at = ? WHERE id = ?", (status, reason, now(), job_id))
        self.db.commit()
        self.event(job_id, "status", f"{status}: {reason}" if reason else status)

    def set_score(self, job_id: str, score: int, details: dict[str, Any]) -> None:
        self.db.execute(
            "UPDATE jobs SET score = ?, score_details = ?, updated_at = ? WHERE id = ?",
            (int(score), json.dumps(details, ensure_ascii=False), now(), job_id),
        )
        self.db.commit()

    def set_notes(self, job_id: str, notes: str) -> None:
        self.db.execute("UPDATE jobs SET notes = ? WHERE id = ?", (notes, job_id))
        self.db.commit()

    def counts(self) -> dict[str, int]:
        return {row[0]: row[1] for row in self.db.execute("SELECT status, count(*) FROM jobs GROUP BY status")}

    def already_applied_like(self, job: Job) -> bool:
        """Se uma candidatura a esta mesma vaga (por qualquer fonte) já foi enviada."""
        row = self.db.execute(
            f"SELECT 1 FROM jobs WHERE (dedupe_key = ? OR apply_url = ?) AND status IN ({','.join('?' for _ in SENT)}) LIMIT 1",
            (job.dedupe_key, job.apply_url, *SENT),
        ).fetchone()
        return row is not None

    # ------------------------------------------------------------------ candidaturas

    def start_application(self, job_id: str, mode: str, resume: str = "", cover: str = "") -> int:
        cursor = self.db.execute(
            "INSERT INTO applications (job_id, started_at, mode, resume_path, cover_letter_path) VALUES (?,?,?,?,?)",
            (job_id, now(), mode, resume, cover),
        )
        self.db.commit()
        return int(cursor.lastrowid)

    def finish_application(self, application_id: int, **values: Any) -> None:
        allowed = {"status", "reason", "summary", "final_url", "evidence", "screenshot", "steps", "cost_usd", "resume_path", "cover_letter_path"}
        values = {key: value for key, value in values.items() if key in allowed}
        values["finished_at"] = now()
        sets = ", ".join(f"{key} = ?" for key in values)
        self.db.execute(f"UPDATE applications SET {sets} WHERE id = ?", (*values.values(), application_id))
        self.db.commit()

    def record_field(self, application_id: int, question: str, answer: str, kind: str = "") -> None:
        self.db.execute(
            "INSERT INTO application_fields (application_id, question, answer, kind, at) VALUES (?,?,?,?,?)",
            (application_id, question[:500], answer[:4000], kind, now()),
        )
        self.db.commit()

    def application_fields(self, application_id: int) -> list[dict[str, str]]:
        """O que foi preenchido, a última resposta de cada pergunta."""
        rows = self.db.execute(
            "SELECT question, answer, kind FROM application_fields WHERE application_id = ? ORDER BY id", (application_id,)
        ).fetchall()
        latest: dict[str, dict[str, str]] = {}
        for row in rows:
            latest[row["question"]] = {"question": row["question"], "answer": row["answer"], "kind": row["kind"]}
        return list(latest.values())

    def applications(self, job_id: str | None = None, limit: int = 200) -> list[dict[str, Any]]:
        query = (
            "SELECT a.*, j.title, j.company, j.url FROM applications a JOIN jobs j ON j.id = a.job_id"
            + (" WHERE a.job_id = ?" if job_id else "")
            + " ORDER BY a.id DESC LIMIT ?"
        )
        params = (job_id, limit) if job_id else (limit,)
        return [dict(row) for row in self.db.execute(query, params).fetchall()]

    def sent_today(self) -> int:
        since = (datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds")
        row = self.db.execute(
            "SELECT count(*) FROM applications WHERE started_at >= ? AND status IN ('submitted','unconfirmed')", (since,)
        ).fetchone()
        return int(row[0])

    def total_cost(self) -> float:
        return float(self.db.execute("SELECT coalesce(sum(cost_usd), 0) FROM applications").fetchone()[0])

    # ------------------------------------------------------------------ banco de respostas

    def answers(self, include_unreviewed: bool = True) -> list[dict[str, Any]]:
        query = "SELECT * FROM answers" + ("" if include_unreviewed else " WHERE needs_review = 0") + " ORDER BY needs_review DESC, uses DESC"
        return [dict(row) for row in self.db.execute(query).fetchall()]

    def set_answer(self, question: str, answer: str, source: str, needs_review: bool = False) -> None:
        key = normalize(question)[:300]
        if not key:
            return
        existing = self.db.execute("SELECT source FROM answers WHERE key = ?", (key,)).fetchone()
        # Uma resposta sua nunca é sobrescrita pelo que o robô aprendeu.
        if existing and existing["source"] == "user" and source != "user":
            self.db.execute("UPDATE answers SET uses = uses + 1 WHERE key = ?", (key,))
        else:
            self.db.execute(
                "INSERT INTO answers (key, question, answer, source, needs_review, uses, updated_at) VALUES (?,?,?,?,?,1,?) "
                "ON CONFLICT(key) DO UPDATE SET question=excluded.question, answer=excluded.answer, source=excluded.source, "
                "needs_review=excluded.needs_review, uses=answers.uses+1, updated_at=excluded.updated_at",
                (key, question[:500], answer[:4000], source, int(needs_review), now()),
            )
        self.db.commit()

    def review_answer(self, key: str, answer: str | None = None) -> None:
        if answer is None:
            self.db.execute("UPDATE answers SET needs_review = 0, source = 'user', updated_at = ? WHERE key = ?", (now(), key))
        else:
            self.db.execute("UPDATE answers SET answer = ?, needs_review = 0, source = 'user', updated_at = ? WHERE key = ?", (answer, now(), key))
        self.db.commit()

    def delete_answer(self, key: str) -> None:
        self.db.execute("DELETE FROM answers WHERE key = ?", (key,))
        self.db.commit()

    # ------------------------------------------------------------------ contas em sites de vagas

    def account(self, host: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT * FROM accounts WHERE host = ?", (host,)).fetchone()
        return dict(row) if row else None

    def set_account(self, host: str, email: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO accounts (host, email, created_at) VALUES (?,?,?)", (host, email, now()))
        self.db.commit()

    def accounts(self) -> list[dict[str, Any]]:
        return [dict(row) for row in self.db.execute("SELECT * FROM accounts ORDER BY created_at DESC")]

    # ------------------------------------------------------------------ registro e chaves

    def event(self, job_id: str | None, kind: str, message: str) -> None:
        self.db.execute("INSERT INTO events (job_id, at, kind, message) VALUES (?,?,?,?)", (job_id, now(), kind, message[:2000]))
        self.db.commit()

    def events(self, job_id: str, limit: int = 50) -> list[dict[str, Any]]:
        rows = self.db.execute("SELECT * FROM events WHERE job_id = ? ORDER BY id DESC LIMIT ?", (job_id, limit)).fetchall()
        return [dict(row) for row in rows]

    def get_value(self, name: str) -> str | None:
        row = self.db.execute("SELECT value FROM kv WHERE name = ?", (name,)).fetchone()
        return row[0] if row else None

    def set_value(self, name: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO kv (name, value) VALUES (?, ?)", (name, value))
        self.db.commit()

    # ------------------------------------------------------------------ exportação

    def export_csv(self, path: Path) -> int:
        """candidaturas.csv para abrir no Excel/Planilhas."""
        rows = self.applications(limit=100000)
        formula = ("=", "+", "-", "@")
        with path.open("w", newline="", encoding="utf-8-sig") as out:
            writer = csv.writer(out)
            writer.writerow(["Quando", "Empresa", "Vaga", "Status", "Motivo", "Evidência", "Link da vaga", "Endereço final", "Custo (US$)"])
            for row in rows:
                cells = [
                    row["started_at"], row["company"], row["title"], STATUS_LABELS.get(row["status"], row["status"]), row["reason"],
                    row["evidence"], row["url"], row["final_url"], f"{row['cost_usd']:.4f}",
                ]
                writer.writerow(["'" + cell if isinstance(cell, str) and cell.startswith(formula) else cell for cell in cells])
        return len(rows)


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _extra(job: Job) -> str:
    return json.dumps(job.extra, ensure_ascii=False, default=str)


def _stored(row: sqlite3.Row) -> StoredJob:
    posted = datetime.fromisoformat(row["posted_at"]) if row["posted_at"] else None
    try:
        extra = json.loads(row["extra"] or "{}")
    except (IndexError, ValueError):
        extra = {}
    job = Job(
        source=row["source"], external_id=row["external_id"], title=row["title"], company=row["company"], url=row["url"],
        location=row["location"], remote=bool(row["remote"]), apply_url=row["apply_url"], description=row["description"],
        salary=row["salary"], employment_type=row["employment_type"], posted_at=posted, region=row["region"], extra=extra,
    )
    details = json.loads(row["score_details"]) if row["score_details"] else {}
    return StoredJob(job, row["status"], row["status_reason"], row["score"], details, row["found_at"], row["notes"])
