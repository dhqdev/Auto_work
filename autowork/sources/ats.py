"""Páginas de carreira das empresas, pelas APIs públicas dos sistemas de recrutamento (ATS).

Cada uma lista TODAS as vagas de uma empresa; o filtro local escolhe as que combinam com você.
No config.yaml, em `companies`, vai o identificador da empresa como aparece no endereço:
  Greenhouse      boards.greenhouse.io/<empresa>
  Lever           jobs.lever.co/<empresa>
  Ashby           jobs.ashbyhq.com/<empresa>
  Workable        apply.workable.com/<empresa>
  SmartRecruiters jobs.smartrecruiters.com/<empresa>
  Recruitee       <empresa>.recruitee.com
"""

from __future__ import annotations

from collections.abc import Iterator

from autowork.models import Job, normalize
from autowork.sources.base import Http, JobSource, SearchQuery, SourceError, html_to_text, looks_remote, parse_date, text_of


class Greenhouse(JobSource):
    name = "greenhouse"
    needs_companies = True
    home = "https://boards.greenhouse.io"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for board in query.companies:
            data = http.get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs", {"content": "true"})
            for item in (data or {}).get("jobs") or []:
                url = item.get("absolute_url") or ""
                if not url:
                    continue
                location = text_of(item.get("location"))
                yield Job(
                    source=self.name,
                    external_id=f"{board}-{item.get('id')}",
                    title=(item.get("title") or "").strip(),
                    company=(item.get("company_name") or board).strip(),
                    url=url,
                    location=location,
                    remote=looks_remote(location),
                    description=html_to_text(item.get("content")),
                    posted_at=parse_date(item.get("first_published") or item.get("updated_at")),
                )


class Lever(JobSource):
    name = "lever"
    needs_companies = True
    home = "https://jobs.lever.co"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for company in query.companies:
            try:
                data = http.get_json(f"https://api.lever.co/v0/postings/{company}", {"mode": "json"})
            except SourceError:
                # Empresas na região europeia ficam em outro endereço.
                data = http.get_json(f"https://api.eu.lever.co/v0/postings/{company}", {"mode": "json"})
            for item in data or []:
                url = item.get("hostedUrl") or ""
                if not url:
                    continue
                categories = item.get("categories") or {}
                location = text_of(categories.get("location")) or text_of(categories.get("allLocations"))
                workplace = (item.get("workplaceType") or "").lower()
                parts = [item.get("descriptionPlain") or html_to_text(item.get("description"))]
                for block in item.get("lists") or []:
                    parts.append(f"{block.get('text', '')}\n{html_to_text(block.get('content'))}")
                parts.append(item.get("additionalPlain") or html_to_text(item.get("additional")))
                salary = item.get("salaryRange") or {}
                yield Job(
                    source=self.name,
                    external_id=str(item.get("id") or ""),
                    title=(item.get("text") or "").strip(),
                    company=company,
                    url=url,
                    apply_url=item.get("applyUrl") or url.rstrip("/") + "/apply",
                    location=location,
                    remote=workplace == "remote" or looks_remote(location),
                    description="\n\n".join(part for part in parts if part).strip(),
                    employment_type=text_of(categories.get("commitment")),
                    salary=_salary(salary.get("min"), salary.get("max"), salary.get("currency"), salary.get("interval")),
                    posted_at=parse_date(item.get("createdAt")),
                )


class Ashby(JobSource):
    name = "ashby"
    needs_companies = True
    home = "https://jobs.ashbyhq.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for board in query.companies:
            data = http.get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}", {"includeCompensation": "true"})
            for item in (data or {}).get("jobs") or []:
                if item.get("isListed") is False:
                    continue
                url = item.get("jobUrl") or ""
                if not url:
                    continue
                location = text_of(item.get("location"))
                secondary = [text_of(place) for place in item.get("secondaryLocations") or []]
                compensation = item.get("compensation") or {}
                yield Job(
                    source=self.name,
                    external_id=str(item.get("id") or url.rstrip("/").rsplit("/", 1)[-1]),
                    title=(item.get("title") or "").strip(),
                    company=board,
                    url=url,
                    apply_url=item.get("applyUrl") or url,
                    location=", ".join(part for part in [location, *secondary] if part),
                    remote=bool(item.get("isRemote")) or (item.get("workplaceType") or "").lower() == "remote",
                    description=item.get("descriptionPlain") or html_to_text(item.get("descriptionHtml")),
                    employment_type=item.get("employmentType") or "",
                    salary=compensation.get("compensationTierSummary") or compensation.get("scrapeableCompensationSalarySummary") or "",
                    posted_at=parse_date(item.get("publishedAt")),
                )


class Workable(JobSource):
    name = "workable"
    needs_companies = True
    home = "https://apply.workable.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for account in query.companies:
            data = http.get_json(f"https://apply.workable.com/api/v1/widget/accounts/{account}", {"details": "true"})
            company = (data or {}).get("name") or account
            for item in (data or {}).get("jobs") or []:
                url = item.get("url") or item.get("shortlink") or ""
                if not url:
                    continue
                location = ", ".join(part for part in (item.get("city"), item.get("state"), item.get("country")) if part)
                yield Job(
                    source=self.name,
                    external_id=str(item.get("shortcode") or ""),
                    title=(item.get("title") or "").strip(),
                    company=company,
                    url=url,
                    apply_url=item.get("application_url") or url,
                    location=location,
                    remote=bool(item.get("telecommuting")) or looks_remote(location),
                    description=html_to_text(item.get("description")),
                    employment_type=item.get("employment_type") or "",
                    posted_at=parse_date(item.get("published_on") or item.get("created_at")),
                )


class SmartRecruiters(JobSource):
    name = "smartrecruiters"
    needs_companies = True
    home = "https://jobs.smartrecruiters.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for company in query.companies:
            offset = 0
            while offset < max(query.max_results, 100):
                data = http.get_json(
                    f"https://api.smartrecruiters.com/v1/companies/{company}/postings", {"limit": 100, "offset": offset}
                )
                items = (data or {}).get("content") or []
                for item in items:
                    posting_id = str(item.get("id") or "")
                    if not posting_id:
                        continue
                    place = item.get("location") or {}
                    location = place.get("fullLocation") or ", ".join(
                        part for part in (place.get("city"), place.get("region"), place.get("country")) if part
                    )
                    url = f"https://jobs.smartrecruiters.com/{company}/{posting_id}"
                    title = (item.get("name") or "").strip()
                    description = ""
                    # A lista não traz a descrição: busca o detalhe só das vagas cujo título combina com a busca.
                    if item.get("ref") and _title_matches(title, query.keywords):
                        try:
                            detail = http.get_json(item["ref"])
                            sections = ((detail or {}).get("jobAd") or {}).get("sections") or {}
                            description = "\n\n".join(
                                html_to_text((sections.get(key) or {}).get("text"))
                                for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation")
                                if (sections.get(key) or {}).get("text")
                            )
                            url = (detail or {}).get("postingUrl") or url
                        except SourceError:
                            pass
                    yield Job(
                        source=self.name,
                        external_id=posting_id,
                        title=title,
                        company=text_of(item.get("company")) or company,
                        url=url,
                        location=location,
                        description=description,
                        remote=bool(place.get("remote")) or looks_remote(location),
                        employment_type=text_of(item.get("typeOfEmployment")),
                        posted_at=parse_date(item.get("releasedDate")),
                    )
                offset += 100
                if len(items) < 100 or offset >= int((data or {}).get("totalFound") or 0):
                    break


class Recruitee(JobSource):
    name = "recruitee"
    needs_companies = True
    home = "https://recruitee.com"

    def search(self, http: Http, query: SearchQuery) -> Iterator[Job]:
        for company in query.companies:
            data = http.get_json(f"https://{company}.recruitee.com/api/offers/")
            for item in (data or {}).get("offers") or []:
                url = item.get("careers_url") or ""
                if not url:
                    continue
                location = item.get("location") or ", ".join(part for part in (item.get("city"), item.get("country")) if part)
                description = "\n\n".join(html_to_text(item.get(key)) for key in ("description", "requirements") if item.get(key))
                yield Job(
                    source=self.name,
                    external_id=str(item.get("id") or item.get("slug") or ""),
                    title=(item.get("title") or "").strip(),
                    company=item.get("company_name") or company,
                    url=url,
                    apply_url=item.get("careers_apply_url") or url,
                    location=location,
                    remote=bool(item.get("remote")) or looks_remote(location),
                    description=description,
                    employment_type=item.get("employment_type_code") or "",
                    posted_at=parse_date(item.get("published_at") or item.get("created_at")),
                )


def _salary(low: object, high: object, currency: object, interval: object) -> str:
    if not low and not high:
        return ""
    span = f"{low or ''}–{high or ''}".strip("–")
    return " ".join(part for part in (str(currency or ""), span, str(interval or "")) if part)


def _title_matches(title: str, keywords: list[str]) -> bool:
    normalized = normalize(title)
    return not keywords or any(all(word in normalized for word in normalize(keyword).split()) for keyword in keywords)
