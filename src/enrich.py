from __future__ import annotations

import time
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from rich.console import Console
from tenacity import retry, stop_after_attempt, wait_exponential

from .models import LeadCandidate, RawHit
from .quality import apply_quality_checks
from .utils import (
    MID_MARKET_PATTERNS,
    TECH_HINT_PATTERNS,
    clean_company_name,
    extract_domain,
    extract_emails,
    extract_phones,
    find_pattern_hits,
    is_blocked_domain,
    normalize_url,
)

console = Console()


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=0.8, min=1, max=4))
def _fetch(client: httpx.Client, url: str) -> httpx.Response:
    return client.get(url, follow_redirects=True)


def _visible_text(soup: BeautifulSoup) -> str:
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    return " ".join(soup.stripped_strings)


def enrich_hit(client: httpx.Client, hit: RawHit, config: dict) -> LeadCandidate | None:
    blocklist = config.get("blocklist_domains", [])
    domain = extract_domain(hit.url)
    if is_blocked_domain(domain, blocklist):
        # LinkedIn rows may only have a Google search placeholder — still keep company
        if hit.source.startswith("linkedin") and hit.title:
            lead = LeadCandidate(
                company_name=hit.title.strip(),
                website=hit.url if "linkedin.com" not in (hit.url or "") else "",
                domain="",
                industry=hit.industry,
                industry_label=hit.industry_label,
                location_hint=hit.location_hint,
                source=hit.source,
                source_url=hit.url,
                snippet=hit.snippet[:400],
                description=hit.snippet[:800],
                linkedin_company_url=hit.linkedin_company_url,
                decision_maker=hit.decision_maker,
                decision_maker_title=hit.decision_maker_title,
                decision_maker_profile_url=hit.decision_maker_profile_url,
                status="pending_verification",
                notes=f"needs_website_resolution|query={hit.query}",
            )
            return apply_quality_checks(lead, config, page_text=hit.snippet)
        return None

    homepage = normalize_url(f"https://{domain}")
    crawler_cfg = config.get("crawler", {})
    about_paths = crawler_cfg.get("follow_about_paths", [])

    description = hit.snippet
    page_text = hit.snippet
    page_title = hit.title
    final_url = homepage
    http_status: int | None = None
    redirected = False
    final_domain = domain

    try:
        resp = _fetch(client, homepage)
        http_status = resp.status_code
        final_url = str(resp.url)
        final_domain = extract_domain(final_url) or domain
        start_host = urlparse(homepage).netloc.lower().removeprefix("www.")
        end_host = urlparse(final_url).netloc.lower().removeprefix("www.")
        redirected = start_host != end_host or len(resp.history) > 0

        if resp.status_code < 400:
            soup = BeautifulSoup(resp.text, "lxml")
            page_title = soup.title.get_text(strip=True) if soup.title else hit.title
            meta = soup.find("meta", attrs={"name": "description"}) or soup.find(
                "meta", attrs={"property": "og:description"}
            )
            meta_desc = (meta.get("content") if meta else "") or ""
            page_text = _visible_text(soup)[:12000]
            description = (meta_desc or page_text[:500]).strip()

            for path in about_paths[:2]:
                about_url = urljoin(homepage.rstrip("/") + "/", path.lstrip("/"))
                try:
                    ar = client.get(about_url, follow_redirects=True)
                    if ar.status_code < 400 and len(ar.text) > 500:
                        asoup = BeautifulSoup(ar.text, "lxml")
                        about_text = _visible_text(asoup)[:8000]
                        page_text += "\n" + about_text
                        if len(description) < 120:
                            description = about_text[:500]
                        break
                except Exception:  # noqa: BLE001
                    continue
        else:
            page_title = hit.title
    except Exception as exc:  # noqa: BLE001
        console.print(f"  [dim]enrich skip {domain}: {exc}[/dim]")
        page_title = hit.title
        http_status = http_status or 0

    company = clean_company_name(page_title or hit.title, domain)
    if hit.source.startswith("linkedin") and hit.title:
        company = hit.title.strip()

    emails = extract_emails(page_text, domain)
    phones = extract_phones(page_text)
    mid_hints = find_pattern_hits(page_text, MID_MARKET_PATTERNS)
    tech_hints = find_pattern_hits(page_text, TECH_HINT_PATTERNS)

    notes = f"query={hit.query}" if hit.query else ""
    if hit.decision_maker:
        notes = (notes + " | " if notes else "") + f"DM={hit.decision_maker}"

    lead = LeadCandidate(
        company_name=company,
        website=final_url if final_url.startswith("http") else homepage,
        domain=final_domain or domain,
        industry=hit.industry,
        industry_label=hit.industry_label,
        location_hint=hit.location_hint,
        source=hit.source,
        source_url=hit.url,
        snippet=hit.snippet[:400],
        description=description[:800],
        emails=emails,
        phones=phones,
        tech_hints=tech_hints,
        mid_market_hints=mid_hints,
        linkedin_company_url=hit.linkedin_company_url,
        decision_maker=hit.decision_maker,
        decision_maker_title=hit.decision_maker_title,
        decision_maker_profile_url=hit.decision_maker_profile_url,
        status="pending_verification",
        notes=notes,
    )
    return apply_quality_checks(
        lead,
        config,
        page_text=page_text,
        page_title=page_title,
        http_status=http_status,
        redirected=redirected,
        final_domain=final_domain,
    )


def enrich_hits(hits: list[RawHit], config: dict) -> list[LeadCandidate]:
    from .dedupe import dedupe_hits
    from .sources.linkedin_csv import resolve_company_website

    crawler_cfg = config.get("crawler", {})
    timeout = float(crawler_cfg.get("request_timeout_sec", 20))
    delay = float(crawler_cfg.get("delay_between_requests_sec", 1.2))
    max_pages = int(crawler_cfg.get("max_pages_to_enrich", 150))
    ua = crawler_cfg.get("user_agent", "AmericanTeamICPBot/1.0")
    blocklist = config.get("blocklist_domains", [])
    resolve_missing = bool(
        config.get("linkedin", {}).get("resolve_websites_on_enrich", True)
    )

    prepared: list[RawHit] = []
    seen_keys: set[str] = set()

    hits = dedupe_hits(hits)

    for hit in hits:
        url = hit.url
        domain = extract_domain(url)
        needs_resolve = (
            hit.source.startswith("linkedin")
            and resolve_missing
            and (
                not domain
                or is_blocked_domain(domain, blocklist)
                or "google.com/search" in (url or "").lower()
            )
        )
        if needs_resolve and hit.title:
            console.print(f"  [dim]resolve website:[/dim] {hit.title}")
            found = resolve_company_website(hit.title, hit.location_hint)
            if found:
                hit = RawHit(
                    title=hit.title,
                    url=found,
                    snippet=hit.snippet,
                    industry=hit.industry,
                    industry_label=hit.industry_label,
                    location_hint=hit.location_hint,
                    source=hit.source,
                    query=hit.query,
                    linkedin_company_url=hit.linkedin_company_url,
                    decision_maker=hit.decision_maker,
                    decision_maker_title=hit.decision_maker_title,
                    decision_maker_profile_url=hit.decision_maker_profile_url,
                )
                domain = extract_domain(found)

        key = domain or f"name:{hit.title.lower().strip()}"
        if key in seen_keys:
            continue
        if domain and is_blocked_domain(domain, blocklist) and not hit.source.startswith(
            "linkedin"
        ):
            continue
        seen_keys.add(key)
        prepared.append(hit)
        if len(prepared) >= max_pages:
            break

    console.print(f"[cyan]Enriching[/cyan] {len(prepared)} unique company domains…")
    leads: list[LeadCandidate] = []
    from .checkpoint import get_checkpoint
    from .scoring import score_lead

    store = get_checkpoint()
    headers = {"User-Agent": ua, "Accept": "text/html,application/xhtml+xml"}
    with httpx.Client(timeout=timeout, headers=headers) as client:
        for i, hit in enumerate(prepared, 1):
            console.print(f"  [{i}/{len(prepared)}] {extract_domain(hit.url) or hit.title}")
            lead = enrich_hit(client, hit, config)
            if lead:
                lead = score_lead(lead, config)
                leads.append(lead)
                if store is not None:
                    store.save_lead(lead)
            time.sleep(delay)

    return leads
