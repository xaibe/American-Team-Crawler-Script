"""
Live LinkedIn company discovery for ICP list building.

Uses decision-maker people search (CIO/CTO/IT Director/…) then extracts unique
companies — matching the SDR playbook — and resolves each company's website.

Requires either:
  - LINKEDIN_COOKIE (li_at) in environment / .env, or
  - the LinkedIn Scrapper Help service available on LINKEDIN_HELP_API_URL

LinkedIn automation can violate LinkedIn's Terms of Service and risk account
restriction. Prefer Sales Navigator CSV export when possible. Use only with an
account you own, low volumes, and human delays.
"""
from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Iterator
from urllib.parse import quote_plus

from rich.console import Console

from ..models import RawHit

console = Console()

# Playbook decision-makers / hiring signals → company discovery queries
DEFAULT_TITLES = [
    "CIO",
    "CTO",
    "IT Director",
    "VP Operations",
    "Chief Information Officer",
    "Digital Transformation",
    "Cloud Engineer",
    "ERP",
    "Cybersecurity Manager",
]


def _load_dotenv(root: Path) -> None:
    env_path = root / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def _build_queries(config: dict, industries: list[str] | None) -> list[tuple[str, str, str, str]]:
    li_cfg = config.get("linkedin", {})
    titles = li_cfg.get("decision_maker_titles", DEFAULT_TITLES)
    locations = config.get("icp", {}).get("locations", ["New Jersey"])[:2]
    detail = config.get("industries_detail", {})
    selected = industries or list(detail.keys())
    max_q = int(li_cfg.get("max_queries_per_industry", 4))

    out: list[tuple[str, str, str, str]] = []
    for ind in selected:
        meta = detail.get(ind, {})
        label = meta.get("label", ind)
        industry_word = meta.get("keywords", [ind])[0]
        count = 0
        for title in titles:
            for loc in locations:
                q = f"{title} {industry_word} {loc}"
                out.append((q, ind, label, loc))
                count += 1
                if count >= max_q:
                    break
            if count >= max_q:
                break
    return out


def _via_help_api(query: str, max_results: int, api_url: str) -> list[dict]:
    """Call Linkedin Scrapper Help HTTP API if running."""
    import httpx

    # Flexible endpoints used by help apps
    candidates = [
        f"{api_url.rstrip('/')}/api/search",
        f"{api_url.rstrip('/')}/api/profiles/search",
        f"{api_url.rstrip('/')}/search",
    ]
    payload = {
        "keyword": query,
        "keywords": [query],
        "max_results": max_results,
        "max_results_per_keyword": max_results,
        "filters": {"location": None},
    }
    for url in candidates:
        try:
            r = httpx.post(url, json=payload, timeout=120)
            if r.status_code >= 400:
                continue
            data = r.json()
            if isinstance(data, list):
                return data
            for key in ("candidates", "results", "data", "items"):
                if isinstance(data.get(key), list):
                    return data[key]
        except Exception:  # noqa: BLE001
            continue
    return []


def _via_linkedin_spider(query: str, max_results: int, location: str, cookie: str) -> list[dict]:
    """Use linkedin-spider the same way Linkedin Scrapper Help does."""
    try:
        from linkedin_spider import LinkedinSpider, ScraperConfig
    except ImportError as exc:
        raise RuntimeError(
            "linkedin-spider is not installed. "
            "pip install linkedin-spider  OR use --linkedin-csv / LINKEDIN_HELP_API_URL"
        ) from exc

    config = ScraperConfig(
        headless=True,
        stealth_mode=True,
        human_delay_range=(3.0, 8.0),
    )
    spider = LinkedinSpider(li_at_cookie=cookie, config=config)
    try:
        filters = {"location": location} if location else None
        raw = spider.search_profiles(query, max_results=max_results, filters=filters) or []
        rows = []
        for item in raw:
            if isinstance(item, dict):
                rows.append(item)
            else:
                rows.append(
                    {
                        "name": getattr(item, "name", None),
                        "headline": getattr(item, "headline", None),
                        "current_title": getattr(item, "current_title", None),
                        "current_company": getattr(item, "current_company", None),
                        "location": getattr(item, "location", None),
                        "profile_url": getattr(item, "profile_url", None)
                        or getattr(item, "url", None),
                    }
                )
        return rows
    finally:
        try:
            spider.close()
        except Exception:  # noqa: BLE001
            pass


def _normalize_person(row: dict) -> dict:
    company = (
        row.get("current_company")
        or row.get("company")
        or row.get("currentCompany")
        or ""
    )
    # Sometimes company is buried in headline: "CIO at Acme Health"
    headline = row.get("headline") or row.get("subtitle") or ""
    title = row.get("current_title") or row.get("title") or ""
    if not company and " at " in (headline or ""):
        parts = headline.split(" at ", 1)
        title = title or parts[0].strip()
        company = parts[1].strip()
    return {
        "name": (row.get("name") or row.get("full_name") or "").strip(),
        "title": (title or headline or "").strip(),
        "company": company.strip(),
        "location": (row.get("location") or "").strip(),
        "profile_url": (
            row.get("profile_url") or row.get("url") or row.get("linkedin_url") or ""
        ).strip(),
        "headline": headline.strip(),
    }


def discover_from_linkedin_live(
    config: dict,
    industries: list[str] | None = None,
    project_root: Path | None = None,
) -> Iterator[RawHit]:
    root = project_root or Path.cwd()
    _load_dotenv(root)

    li_cfg = config.get("linkedin", {})
    if not li_cfg.get("enabled", False):
        console.print("[yellow]LinkedIn live crawl disabled in config (linkedin.enabled=false).[/yellow]")
        return

    console.print(
        "[yellow]LinkedIn live mode:[/yellow] use only on accounts you own; "
        "prefer Sales Nav CSV to reduce ToS / ban risk."
    )

    max_results = int(li_cfg.get("max_results_per_query", 15))
    # Default 60s between LinkedIn searches to reduce rate-limit / ToS risk
    delay = float(li_cfg.get("delay_between_queries_sec", 60))
    if delay < 60:
        console.print(
            f"[yellow]Raising LinkedIn search gap from {delay}s to 60s "
            f"(minimum recommended).[/yellow]"
        )
        delay = 60.0
    api_url = os.environ.get("LINKEDIN_HELP_API_URL") or li_cfg.get("help_api_url") or ""
    cookie = os.environ.get("LINKEDIN_COOKIE") or li_cfg.get("li_at_cookie") or ""

    queries = _build_queries(config, industries)
    console.print(
        f"[cyan]LinkedIn live discovery:[/cyan] {len(queries)} queries "
        f"(waiting {int(delay)}s between each)"
    )

    seen_companies: set[str] = set()

    for idx, (query, industry, label, location) in enumerate(queries):
        if idx > 0:
            console.print(
                f"  [dim]Waiting {int(delay)}s before next LinkedIn search…[/dim]"
            )
            time.sleep(delay)

        console.print(f"  · LI search: {query}")
        rows: list[dict] = []
        batch: list = []
        try:
            if api_url:
                rows = _via_help_api(query, max_results, api_url)
            elif cookie:
                rows = _via_linkedin_spider(query, max_results, location, cookie)
            else:
                console.print(
                    "[red]No LinkedIn auth configured.[/red] Set LINKEDIN_COOKIE "
                    "or LINKEDIN_HELP_API_URL, or use --linkedin-csv."
                )
                return
        except Exception as exc:  # noqa: BLE001
            console.print(f"  [yellow]LinkedIn query failed:[/yellow] {exc}")
            continue

        for row in rows:
            person = _normalize_person(row if isinstance(row, dict) else {})
            company = person["company"]
            if not company or len(company) < 2:
                continue
            key = company.lower()
            if key in seen_companies:
                continue
            # Skip obvious non-companies
            if key in {"linkedin", "self-employed", "freelance", "n/a", "none"}:
                continue
            seen_companies.add(key)

            # Do not resolve website here (slow); enrich stage handles it
            url = f"https://www.google.com/search?q={quote_plus(company + ' official website')}"
            snippet = (
                f"LinkedIn DM signal: {person['name']} — {person['title']} @ {company}. "
                f"Profile: {person['profile_url']}"
            )
            hit = RawHit(
                title=company,
                url=url,
                snippet=snippet,
                industry=industry,
                industry_label=label,
                location_hint=person["location"] or location,
                source="linkedin_live",
                query=query,
                linkedin_company_url="",
                decision_maker=person["name"],
                decision_maker_title=person["title"],
                decision_maker_profile_url=person["profile_url"],
            )
            batch.append(hit)
            yield hit

        from ..checkpoint import get_checkpoint

        store = get_checkpoint()
        if store is not None:
            store.save_hits_batch(batch, source="linkedin_live", query=query)
