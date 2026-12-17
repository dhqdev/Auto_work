"""Gupy: a maior plataforma de recrutamento do Brasil. Usa a busca pública do portal de vagas
(a mesma que o site portal.gupy.io usa), sem login."""

from __future__ import annotations

from collections.abc import Iterator

from autowork.models import Job
from autowork.sources.base import Http, JobSource, SearchQuery, html_to_text, parse_date, text_of

API = "https://portal.api.gupy.io/api/v1/jobs"
PAGE = 50

TYPES = {
    "vacancy_type_effective": "CLT (efetivo)",
    "vacancy_legal_entity": "PJ",
    "vacancy_type_internship": "Estágio",
    "vacancy_type_apprentice": "Jovem aprendiz",
    "vacancy_type_temporary": "Temporário",
    "vacancy_type_talent_pool": "Banco de talentos",
    "vacancy_type_associate": "Associado",
    "vacancy_type_trainee": "Trainee",
    "vacancy_type_freelancer": "Freelancer",
}


class Gupy(JobSource):
    name = "gupy"
    server_side_search = True
    home = "https://portal.gupy.io"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        seen: set[str] = set()
        for keyword in query.keywords:
            offset = 0
            while offset < query.max_results:
                params: dict[str, object] = {"jobName": keyword, "limit": PAGE, "offset": offset}
                if query.remote_only:
                    params["workplaceType"] = "remote"
                data = http.get_json(API, params)
                items = (data or {}).get("data") or []
                for item in items:
                    job = parse_job(item)
                    if job and job.id not in seen:
                        seen.add(job.id)
                        yield job
                total = int(((data or {}).get("pagination") or {}).get("total") or 0)
                offset += PAGE
                if not items or offset >= total:
                    break


def parse_job(item: dict) -> Job | None:
    url = item.get("jobUrl") or ""
    title = item.get("name") or item.get("title") or ""
    if not url or not title:
        return None
    workplace = (item.get("workplaceType") or "").lower()
    remote = bool(item.get("isRemoteWork")) or workplace == "remote"
    location = ", ".join(part for part in (text_of(item.get("city")), text_of(item.get("state"))) if part)
    if remote and not location:
        location = "Remoto"
    elif workplace == "hybrid":
        location = f"{location} (híbrido)" if location else "Híbrido"
    return Job(
        source="gupy",
        external_id=str(item.get("id") or ""),
        title=title.strip(),
        company=(item.get("careerPageName") or item.get("companyName") or "").strip(),
        url=url,
        apply_url=url,
        location=location,
        remote=remote,
        description=html_to_text(item.get("description")),
        employment_type=TYPES.get(item.get("type") or "", item.get("type") or ""),
        posted_at=parse_date(item.get("publishedDate") or item.get("publishedAt")),
        region="Brasil" if remote else "",
        extra={"country": text_of(item.get("country")), "pcd": bool(item.get("disabilities"))},
    )
