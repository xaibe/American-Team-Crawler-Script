"""Discover companies newly registered / formed in 2025–2026 (NJ/NY first)."""
from __future__ import annotations

from typing import Iterator

from ..geo import active_locations, active_state_abbrevs
from ..models import RawHit
from .ddg_helpers import run_ddg_queries


def _build_new_biz_queries(
    config: dict, industries: list[str] | None
) -> list[tuple[str, str, str, str]]:
    detail = config.get("industries_detail", {})
    nb = config.get("sources", {}).get("new_biz", {})
    years = nb.get("years", [2025, 2026])
    year_clause = " OR ".join(str(y) for y in years)
    locations = active_locations(config)
    abbrevs = active_state_abbrevs(config)
    max_q = int(nb.get("max_queries_per_industry", 4))
    selected = industries or list(detail.keys())

    # Formation / registration language used in filings and local press
    formation = (
        "incorporated OR formed OR registered OR "
        '"new company" OR "newly formed" OR "certificate of formation" OR '
        '"articles of incorporation" OR "LLC formed"'
    )

    queries: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind, {})
        label = meta.get("label", ind)
        industry_kw = (meta.get("keywords") or [ind])[0]
        count = 0
        for loc, abbr in zip(locations, abbrevs):
            variants = [
                f'{industry_kw} "{loc}" ({formation}) ({year_clause}) '
                f"-gov -\"state of\" -blog -directory",
                f'{industry_kw} "{abbr}" (LLC OR Inc OR Corp) '
                f'(formed OR incorporated OR registered) ({year_clause}) '
                f"-gov -directory -yelp",
                f'"{loc}" {industry_kw} "opened in {years[-1]}" OR '
                f'"launched in {years[-1]}" OR "founded in {years[0]}" '
                f"company -blog -gov",
            ]
            for q in variants:
                queries.append((q, ind, label, loc))
                count += 1
                if count >= max_q:
                    break
            if count >= max_q:
                break
    return queries


def discover_from_new_biz(
    config: dict, industries: list[str] | None = None
) -> Iterator[RawHit]:
    """
    Search for private-sector companies formed/registered in recent years.
    Note: public SOS databases are often paywalled; this uses open web/press
    signals and flags registration_year during QA when found on-page.
    """
    if not config.get("sources", {}).get("new_biz", {}).get("enabled", True):
        return
    queries = _build_new_biz_queries(config, industries)
    yield from run_ddg_queries(queries, config=config, source_name="new_biz")
