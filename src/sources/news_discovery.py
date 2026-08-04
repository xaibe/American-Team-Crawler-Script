"""News / press / funding trigger discovery (expansion, M&A, PE, facilities)."""
from __future__ import annotations

from typing import Iterator

from ..models import RawHit
from .ddg_helpers import run_ddg_queries

DEFAULT_TRIGGERS = [
    "opens new facility OR warehouse OR clinic OR office",
    "acquires OR acquisition OR merger",
    "private equity OR funding OR investment",
    "expansion OR expanding OR grows",
    "digital transformation OR cloud migration OR ERP",
]


def _build_news_queries(
    config: dict, industries: list[str] | None
) -> list[tuple[str, str, str, str]]:
    from ..geo import active_locations

    detail = config.get("industries_detail", {})
    locations = active_locations(config)
    triggers = config.get("sources", {}).get("news", {}).get("triggers", DEFAULT_TRIGGERS)
    max_q = int(config.get("sources", {}).get("news", {}).get("max_queries_per_industry", 4))
    press = config.get("sources", {}).get("news", {}).get(
        "press_sites",
        ["NJBIZ", "ROI-NJ", "Business Wire", "PR Newswire"],
    )
    selected = industries or list(detail.keys())

    queries: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind, {})
        label = meta.get("label", ind)
        industry_kw = (meta.get("keywords") or [ind])[0]
        count = 0
        for trigger in triggers:
            for loc in locations:
                site_hint = press[count % len(press)] if press else ""
                q = f'{industry_kw} "{loc}" ({trigger}) {site_hint} -gov -blog'.strip()
                queries.append((q, ind, label, loc))
                count += 1
                if count >= max_q:
                    break
            if count >= max_q:
                break
    return queries


def discover_from_news(
    config: dict, industries: list[str] | None = None
) -> Iterator[RawHit]:
    if not config.get("sources", {}).get("news", {}).get("enabled", True):
        return
    queries = _build_news_queries(config, industries)
    yield from run_ddg_queries(queries, config=config, source_name="news")
