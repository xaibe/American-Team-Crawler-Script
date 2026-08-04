"""Hiring / job-board trigger discovery (SDR playbook: hiring = active budget)."""
from __future__ import annotations

from typing import Iterator

from ..models import RawHit
from .ddg_helpers import run_ddg_queries

# Playbook IT hiring roles that signal projects
DEFAULT_ROLES = [
    "CIO",
    "IT Director",
    "Cloud Engineer",
    "ERP specialist",
    "Salesforce admin",
    "Cybersecurity manager",
    "Data analyst",
    "IT project manager",
]


def _build_job_queries(
    config: dict, industries: list[str] | None
) -> list[tuple[str, str, str, str]]:
    from ..geo import active_locations

    detail = config.get("industries_detail", {})
    locations = active_locations(config)
    roles = config.get("sources", {}).get("jobs", {}).get("roles", DEFAULT_ROLES)
    max_q = int(config.get("sources", {}).get("jobs", {}).get("max_queries_per_industry", 4))
    selected = industries or list(detail.keys())

    queries: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind, {})
        label = meta.get("label", ind)
        industry_kw = (meta.get("keywords") or [ind])[0]
        count = 0
        for role in roles:
            for loc in locations:
                # Target company career pages / hiring announcements, not job boards alone
                q = (
                    f'"{role}" hiring OR "we are hiring" OR careers '
                    f'{industry_kw} "{loc}" -indeed -glassdoor -ziprecruiter -linkedin -gov'
                )
                queries.append((q, ind, label, loc))
                count += 1
                if count >= max_q:
                    break
            if count >= max_q:
                break
    return queries


def discover_from_jobs(
    config: dict, industries: list[str] | None = None
) -> Iterator[RawHit]:
    if not config.get("sources", {}).get("jobs", {}).get("enabled", True):
        return
    queries = _build_job_queries(config, industries)
    yield from run_ddg_queries(queries, config=config, source_name="jobs")
