"""Technology-stack / modernization gap discovery (legacy CMS, weak portals)."""
from __future__ import annotations

from typing import Iterator

from ..models import RawHit
from .ddg_helpers import run_ddg_queries

DEFAULT_TECH_QUERIES = [
    '"powered by WordPress" OR "powered by Drupal" OR "Squarespace"',
    '"patient portal" OR "client portal" OR "vendor portal"',
    '"legacy ERP" OR "ERP upgrade" OR "ERP implementation"',
    '"cloud migration" OR "IT modernization" OR "digital transformation"',
]


def _build_tech_queries(
    config: dict, industries: list[str] | None
) -> list[tuple[str, str, str, str]]:
    from ..geo import active_locations

    detail = config.get("industries_detail", {})
    locations = active_locations(config)
    tech_qs = config.get("sources", {}).get("tech", {}).get("queries", DEFAULT_TECH_QUERIES)
    max_q = int(config.get("sources", {}).get("tech", {}).get("max_queries_per_industry", 3))
    selected = industries or list(detail.keys())

    queries: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind, {})
        label = meta.get("label", ind)
        industry_kw = (meta.get("keywords") or [ind])[0]
        count = 0
        for tq in tech_qs:
            for loc in locations:
                q = f'{industry_kw} "{loc}" ({tq}) -linkedin -indeed -gov -blog'
                queries.append((q, ind, label, loc))
                count += 1
                if count >= max_q:
                    break
            if count >= max_q:
                break
    return queries


def discover_from_tech(
    config: dict, industries: list[str] | None = None
) -> Iterator[RawHit]:
    if not config.get("sources", {}).get("tech", {}).get("enabled", True):
        return
    queries = _build_tech_queries(config, industries)
    yield from run_ddg_queries(queries, config=config, source_name="tech")
