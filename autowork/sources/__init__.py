"""As fontes de vagas e a busca em todas elas de uma vez."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from autowork.config import SearchSettings
from autowork.models import Job
from autowork.sources.ats import Ashby, Greenhouse, Lever, Recruitee, SmartRecruiters, Workable
from autowork.sources.base import Http, JobSource, SearchQuery, SourceError
from autowork.sources.gupy import Gupy
from autowork.sources.remote import Arbeitnow, Himalayas, Jobicy, RemoteOK, Remotive

SOURCES: dict[str, type[JobSource]] = {
    cls.name: cls
    for cls in (Gupy, Remotive, Himalayas, Jobicy, Arbeitnow, RemoteOK, Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee)
}


@dataclass
class SearchReport:
    jobs: list[Job] = field(default_factory=list)
    per_source: dict[str, int] = field(default_factory=dict)
    errors: dict[str, str] = field(default_factory=dict)


def search_all(settings: SearchSettings, http: Http, log: Callable[[str], None] = lambda line: None) -> SearchReport:
    """Busca em todas as fontes ativadas. Uma fonte que falha não derruba as outras."""
    report = SearchReport()
    for name, source_settings in settings.sources.items():
        if not source_settings.enabled:
            continue
        cls = SOURCES.get(name)
        if cls is None:
            report.errors[name] = "fonte desconhecida"
            continue
        source = cls()
        if source.needs_companies and not source_settings.companies:
            report.errors[name] = "ativada, mas sem empresas em 'companies' no config.yaml"
            continue
        query = SearchQuery(
            keywords=settings.keywords,
            locations=settings.locations,
            remote_only=settings.remote_only,
            max_results=settings.max_results_per_source,
            max_age_days=settings.max_age_days,
            companies=source_settings.companies,
            options=source_settings.options,
        )
        log(f"Buscando em {name}…")
        count = 0
        try:
            for job in source.search(http, query):
                if job.title and job.url:
                    job.extra.setdefault("server_side_search", source.server_side_search)
                    report.jobs.append(job)
                    count += 1
        except SourceError as error:
            report.errors[name] = str(error)
        except Exception as error:  # noqa: BLE001 - uma fonte com formato inesperado não para a busca
            report.errors[name] = f"{type(error).__name__}: {error}"
        report.per_source[name] = count
    return report


__all__ = ["SOURCES", "Http", "JobSource", "SearchQuery", "SearchReport", "SourceError", "search_all"]
