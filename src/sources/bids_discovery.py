"""Procurement / bid portal opportunity discovery (BidNet, DemandStar, SAM.gov)."""
from __future__ import annotations

from typing import Iterator

from ..models import RawHit
from .ddg_helpers import run_ddg_queries

DEFAULT_PORTALS = [
    "site:bidnetdirect.com",
    "site:demandstar.com",
    "site:sam.gov",
]

DEFAULT_KEYWORDS = [
    "IT services OR software development OR cloud migration",
    "cybersecurity OR managed services OR ERP",
    "digital transformation OR data analytics OR AI",
]


def _build_bid_queries(
    config: dict, industries: list[str] | None
) -> list[tuple[str, str, str, str]]:
    from ..geo import active_state_abbrevs

    detail = config.get("industries_detail", {})
    locations = active_state_abbrevs(config)
    portals = config.get("sources", {}).get("bids", {}).get("portals", DEFAULT_PORTALS)
    keywords = config.get("sources", {}).get("bids", {}).get("keywords", DEFAULT_KEYWORDS)
    max_q = int(config.get("sources", {}).get("bids", {}).get("max_queries_per_industry", 3))
    selected = industries or list(detail.keys())

    queries: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind, {})
        label = meta.get("label", ind)
        industry_kw = (meta.get("keywords") or [ind])[0]
        count = 0
        for portal in portals:
            for kw in keywords:
                loc = locations[count % len(locations)]
                q = f"{portal} {industry_kw} {kw} {loc}"
                queries.append((q, ind, label, loc))
                count += 1
                if count >= max_q:
                    break
            if count >= max_q:
                break
    return queries


def discover_from_bids(
    config: dict, industries: list[str] | None = None
) -> Iterator[RawHit]:
    if not config.get("sources", {}).get("bids", {}).get("enabled", True):
        return
    # Allow bid portal domains even if some directories are blocked elsewhere
    cfg = dict(config)
    block = list(cfg.get("blocklist_domains", []))
    allow = {"bidnetdirect.com", "demandstar.com", "sam.gov", "deltek.com"}
    cfg["blocklist_domains"] = [b for b in block if b.lower() not in allow]

    queries = _build_bid_queries(cfg, industries)
    yield from run_ddg_queries(queries, config=cfg, source_name="bids")
