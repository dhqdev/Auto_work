"""Quadros de vagas remotas com API pública. Cada um pede que se dê crédito e um link para a vaga
original: o Auto_work sempre guarda e mostra o link de origem."""

from __future__ import annotations

from collections.abc import Iterator

from autowork.models import Job
from autowork.sources.base import Http, JobSource, SearchQuery, html_to_text, parse_date, text_of


class Remotive(JobSource):
    name = "remotive"
    server_side_search = True
    home = "https://remotive.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for keyword in query.keywords:
            data = http.get_json("https://remotive.com/api/remote-jobs", {"search": keyword, "limit": query.max_results})
            for item in (data or {}).get("jobs") or []:
                url = item.get("url") or ""
                if not url:
                    continue
                yield Job(
                    source=self.name,
                    external_id=str(item.get("id") or ""),
                    title=(item.get("title") or "").strip(),
                    company=(item.get("company_name") or "").strip(),
                    url=url,
                    location="Remoto",
                    remote=True,
                    region=item.get("candidate_required_location") or "",
                    description=html_to_text(item.get("description")),
                    salary=item.get("salary") or "",
                    employment_type=item.get("job_type") or "",
                    posted_at=parse_date(item.get("publication_date")),
                )


class Himalayas(JobSource):
    name = "himalayas"
    server_side_search = True
    home = "https://himalayas.app"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for keyword in query.keywords:
            data = http.get_json("https://himalayas.app/jobs/api/search", {"q": keyword, "limit": min(query.max_results, 100)})
            for item in (data or {}).get("jobs") or []:
                url = item.get("applicationLink") or item.get("guid") or ""
                if not url:
                    continue
                low, high, currency = item.get("minSalary"), item.get("maxSalary"), item.get("currency") or ""
                yield Job(
                    source=self.name,
                    external_id=str(item.get("guid") or url),
                    title=(item.get("title") or "").strip(),
                    company=(item.get("companyName") or "").strip(),
                    url=item.get("guid") or url,
                    apply_url=url,
                    location="Remoto",
                    remote=True,
                    region=text_of(item.get("locationRestrictions")),
                    description=html_to_text(item.get("description") or item.get("excerpt")),
                    salary=f"{currency} {low or ''}–{high or ''}".strip() if (low or high) else "",
                    employment_type=item.get("employmentType") or "",
                    posted_at=parse_date(item.get("pubDate")),
                )


class Jobicy(JobSource):
    name = "jobicy"
    home = "https://jobicy.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        params: dict[str, object] = {"count": min(query.max_results, 100)}
        params.update(query.options)  # ex.: geo=brazil, industry=dev
        data = http.get_json("https://jobicy.com/api/v2/remote-jobs", params)
        for item in (data or {}).get("jobs") or []:
            url = item.get("url") or ""
            if not url:
                continue
            low, high = item.get("annualSalaryMin"), item.get("annualSalaryMax")
            yield Job(
                source=self.name,
                external_id=str(item.get("id") or ""),
                title=html_to_text(item.get("jobTitle")),
                company=(item.get("companyName") or "").strip(),
                url=url,
                location="Remoto",
                remote=True,
                region=text_of(item.get("jobGeo")),
                description=html_to_text(item.get("jobDescription") or item.get("jobExcerpt")),
                salary=f"{item.get('salaryCurrency') or ''} {low or ''}–{high or ''}/ano".strip() if (low or high) else "",
                employment_type=text_of(item.get("jobType")),
                posted_at=parse_date(item.get("pubDate")),
            )


class Arbeitnow(JobSource):
    name = "arbeitnow"
    home = "https://www.arbeitnow.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        url = "https://www.arbeitnow.com/api/job-board-api"
        fetched = 0
        page = 1
        while fetched < query.max_results * 3 and page <= 5:
            data = http.get_json(url, {"page": page})
            items = (data or {}).get("data") or []
            for item in items:
                link = item.get("url") or ""
                if not link:
                    continue
                fetched += 1
                yield Job(
                    source=self.name,
                    external_id=str(item.get("slug") or ""),
                    title=(item.get("title") or "").strip(),
                    company=(item.get("company_name") or "").strip(),
                    url=link,
                    location=item.get("location") or "",
                    remote=bool(item.get("remote")),
                    description=html_to_text(item.get("description")),
                    employment_type=text_of(item.get("job_types")),
                    posted_at=parse_date(item.get("created_at")),
                )
            if not items or not ((data or {}).get("links") or {}).get("next"):
                break
            page += 1


class RemoteOK(JobSource):
    name = "remoteok"
    home = "https://remoteok.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        data = http.get_json("https://remoteok.com/api")
        for item in data or []:
            # O primeiro item é o aviso legal da API, não uma vaga.
            if not isinstance(item, dict) or not item.get("id") or not item.get("position"):
                continue
            url = item.get("url") or ""
            low, high = item.get("salary_min"), item.get("salary_max")
            yield Job(
                source=self.name,
                external_id=str(item.get("id")),
                title=(item.get("position") or "").strip(),
                company=(item.get("company") or "").strip(),
                url=url,
                apply_url=item.get("apply_url") or url,
                location="Remoto",
                remote=True,
                region=item.get("location") or "",
                description=html_to_text(item.get("description")),
                salary=f"USD {low}–{high}/ano" if (low or high) else "",
                posted_at=parse_date(item.get("epoch") or item.get("date")),
            )
