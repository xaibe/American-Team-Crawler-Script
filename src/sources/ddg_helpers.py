"""Shared DuckDuckGo helpers for non-LinkedIn discovery sources."""
from __future__ import annotations

import re
import time
from typing import Iterator

from ddgs import DDGS
from rich.console import Console

from ..checkpoint import get_checkpoint
from ..models import RawHit
from ..utils import clean_company_name, extract_domain, is_blocked_domain

console = Console()

# Free-host / blog / dummy host patterns (in addition to config blocklist)
HOST_NOISE = (
    "blogspot.",
    "wordpress.com",
    "wixsite.com",
    "weebly.com",
    "godaddysites.com",
    "sites.google.com",
    "tumblr.com",
    "substack.com",
    "medium.com",
    "quora.com",
    "reddit.com",
    "facebook.com",
    "twitter.com",
)


def search_gap_sec(config: dict, source_key: str = "sources") -> float:
    """Seconds between each web search query (default 60)."""
    src = config.get(source_key, {})
    delay = float(
        src.get(
            "delay_between_queries_sec",
            config.get("search", {}).get("delay_between_queries_sec", 60),
        )
    )
    return max(0.0, delay)


def _is_noise_hit(title: str, snippet: str, url: str, config: dict) -> bool:
    blob = f"{title} {snippet} {url}".lower()
    for pat in config.get("noise_title_patterns", []):
        try:
            if re.search(pat, blob, flags=re.I):
                return True
        except re.error:
            if pat.lower() in blob:
                return True
    host = extract_domain(url)
    if any(h in (url or "").lower() or h in host for h in HOST_NOISE):
        return True
    # Reject obvious government pages even if TLD slipped through
    if re.search(r"\.(gov|mil)(/|$)", (url or "").lower()):
        return True
    if re.search(r"\b(state of|city of|township of|borough of|county of)\b", blob):
        if "private" not in blob and "llc" not in blob and "inc" not in blob:
            return True
    return False


def run_ddg_queries(
    queries: list[tuple[str, str, str, str]],
    *,
    config: dict,
    source_name: str,
    max_results: int | None = None,
) -> Iterator[RawHit]:
    """
    queries: list of (query, industry_key, industry_label, location)
    Yields RawHit rows with blocklist filtering.
    Saves a checkpoint after every search query.
    """
    if not queries:
        return

    max_results = max_results or int(
        config.get("search", {}).get("max_results_per_query", 20)
    )
    delay = search_gap_sec(config)
    blocklist = config.get("blocklist_domains", [])
    store = get_checkpoint()

    console.print(
        f"[cyan]{source_name}:[/cyan] {len(queries)} queries "
        f"(waiting {int(delay)}s between each)"
    )

    with DDGS() as ddgs:
        for idx, (query, industry, label, location) in enumerate(queries):
            if idx > 0 and delay > 0:
                console.print(
                    f"  [dim]Waiting {int(delay)}s before next {source_name} search…[/dim]"
                )
                time.sleep(delay)

            console.print(f"  · [{source_name}] {query}")
            batch: list[RawHit] = []
            try:
                results = list(
                    ddgs.text(query, max_results=max_results, region="us-en")
                )
            except Exception as exc:  # noqa: BLE001
                console.print(f"  [yellow]Search failed:[/yellow] {exc}")
                if store is not None:
                    store.save_hits_batch([], source=source_name, query=query)
                continue

            for item in results:
                url = (item.get("href") or item.get("link") or item.get("url") or "").strip()
                title = (item.get("title") or "").strip()
                body = (item.get("body") or item.get("snippet") or "").strip()
                if not url:
                    continue
                domain = extract_domain(url)
                if is_blocked_domain(domain, blocklist):
                    continue
                if _is_noise_hit(title, body, url, config):
                    continue
                hit = RawHit(
                    title=clean_company_name(title, domain) or title,
                    url=url,
                    snippet=body[:400],
                    industry=industry,
                    industry_label=label,
                    location_hint=location,
                    source=source_name,
                    query=query,
                )
                batch.append(hit)
                yield hit

            if store is not None:
                store.save_hits_batch(batch, source=source_name, query=query)
