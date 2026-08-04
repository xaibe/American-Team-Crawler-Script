from __future__ import annotations

from typing import Iterator

from ..models import RawHit
from .ddg_helpers import run_ddg_queries


def _build_queries(config: dict, industries: list[str] | None = None) -> list[tuple[str, str, str, str]]:
    """Return list of (query, industry_key, industry_label, location)."""
    from ..geo import active_locations

    detail = config.get("industries_detail", {})
    locations = active_locations(config)
    intent = config.get("search", {}).get("intent_phrases", ["company"])
    max_q = int(config.get("search", {}).get("max_queries_per_industry", 8))
    neg = config.get("search", {}).get("negative_keywords", "")
    selected = industries or list(detail.keys())

    queries: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind)
        if not meta:
            continue
        label = meta.get("label", ind)
        keywords = meta.get("keywords", [])[:4]
        for loc in locations:
            for kw in keywords:
                for phrase in intent[:2]:
                    q = f'{kw} "{loc}" {phrase} {neg}'.strip()
                    queries.append((q, ind, label, loc))
                    if sum(1 for x in queries if x[1] == ind) >= max_q:
                        break
                if sum(1 for x in queries if x[1] == ind) >= max_q:
                    break
            if sum(1 for x in queries if x[1] == ind) >= max_q:
                break
    return queries


def discover_from_search(
    config: dict,
    industries: list[str] | None = None,
) -> Iterator[RawHit]:
    if not config.get("sources", {}).get("web", {}).get("enabled", True):
        return
    queries = _build_queries(config, industries)
    yield from run_ddg_queries(queries, config=config, source_name="web")
