from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Iterator
from urllib.parse import quote_plus

from ddgs import DDGS
from rich.console import Console

from ..models import RawHit

console = Console()

# Common Sales Navigator / LinkedIn export column aliases
COMPANY_COLS = (
    "company",
    "company name",
    "company_name",
    "account name",
    "account",
    "organization",
    "current company",
    "current_company",
)
WEBSITE_COLS = ("website", "company website", "company_website", "domain", "url")
LINKEDIN_COLS = (
    "company linkedin url",
    "company linkedin",
    "linkedin company url",
    "linkedin url",
    "company url",
    "account linkedin url",
)
LOCATION_COLS = (
    "company location",
    "location",
    "hq location",
    "headquarters",
    "city",
    "company hq",
)
INDUSTRY_COLS = ("industry", "company industry", "account industry")
PERSON_COLS = ("first name", "last name", "full name", "name", "contact name")
TITLE_COLS = ("title", "job title", "headline", "current title", "position", "current_title")
PROFILE_COLS = (
    "profile url",
    "linkedin profile url",
    "person linkedin url",
    "profileurl",
    "profile_url",
)


def _pick(row: dict[str, str], names: tuple[str, ...]) -> str:
    lower_map = {re.sub(r"\s+", " ", k.strip().lower()): (v or "").strip() for k, v in row.items()}
    for name in names:
        if lower_map.get(name):
            return lower_map[name]
    return ""


def _infer_industry(text: str, config: dict) -> tuple[str, str]:
    blob = (text or "").lower()
    detail = config.get("industries_detail", {})
    for key, meta in detail.items():
        label = meta.get("label", key)
        for kw in meta.get("keywords", []):
            if kw.lower() in blob:
                return key, label
        if key.replace("_", " ") in blob or label.lower() in blob:
            return key, label

    # Scraper keyword fallbacks (consultant exports often lack ICP industry tags)
    if any(x in blob for x in ("sap", "erp", "manufactur", "supply chain", "warehouse")):
        return "manufacturing", detail.get("manufacturing", {}).get("label", "Manufacturing")
    if any(x in blob for x in ("logistics", "transport", "fleet", "freight", "trucking")):
        return "logistics", detail.get("logistics", {}).get("label", "Logistics & Transportation")
    if any(x in blob for x in ("health", "hospital", "clinic", "pharma", "medical")):
        return "healthcare", detail.get("healthcare", {}).get("label", "Healthcare")
    if any(
        x in blob
        for x in (
            "school",
            "education",
            "university",
            "college",
            "k-12",
            "k12",
            "charter",
            "campus",
            "lms",
            "edtech",
            "tutoring",
        )
    ):
        return "education", detail.get("education", {}).get("label", "Education")
    if any(x in blob for x in ("consult", "accounting", "law firm", "architect", "engineering")):
        return "professional_services", detail.get("professional_services", {}).get(
            "label", "Professional Services"
        )

    return "professional_services", detail.get("professional_services", {}).get(
        "label", "Professional Services"
    )


def resolve_company_website(company_name: str, location: str = "") -> str:
    """Find an official company website via search (not LinkedIn)."""
    if not company_name:
        return ""
    query = f'"{company_name}" official website {location}'.strip()
    try:
        with DDGS() as ddgs:
            results = list(ddgs.text(query, max_results=8, region="us-en"))
    except Exception:  # noqa: BLE001
        return ""

    block = {
        "linkedin.com",
        "facebook.com",
        "twitter.com",
        "x.com",
        "instagram.com",
        "youtube.com",
        "crunchbase.com",
        "zoominfo.com",
        "apollo.io",
        "bloomberg.com",
        "wikipedia.org",
        "yelp.com",
        "glassdoor.com",
        "indeed.com",
        "rocketreach.co",
        "signalhire.com",
    }
    for item in results:
        url = (item.get("href") or item.get("link") or item.get("url") or "").strip()
        if not url:
            continue
        low = url.lower()
        if any(b in low for b in block):
            continue
        return url
    return ""


def discover_from_linkedin_csv(csv_path: Path, config: dict) -> Iterator[RawHit]:
    """
    Import Sales Navigator / LinkedIn / scraper export CSVs into ICP discovery hits.

    Expected flexible columns: company, website, location, industry, person, title, linkedin urls.
    """
    if not csv_path.exists():
        console.print(f"[yellow]LinkedIn CSV not found:[/yellow] {csv_path}")
        return

    console.print(f"[cyan]LinkedIn CSV import:[/cyan] {csv_path}")
    seen_companies: set[str] = set()
    batch: list[RawHit] = []

    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            company = _pick(row, COMPANY_COLS)
            website = _pick(row, WEBSITE_COLS)
            li_company = _pick(row, LINKEDIN_COLS)
            location = _pick(row, LOCATION_COLS)
            industry_raw = _pick(row, INDUSTRY_COLS)
            person = _pick(row, PERSON_COLS)
            if not person:
                first = _pick(row, ("first name", "firstname"))
                last = _pick(row, ("last name", "lastname"))
                person = f"{first} {last}".strip()
            title = _pick(row, TITLE_COLS)
            profile = _pick(row, PROFILE_COLS)

            if not company:
                continue

            key = company.lower().strip()
            if key in seen_companies:
                continue
            seen_companies.add(key)

            industry_key, industry_label = _infer_industry(
                f"{industry_raw} {company} {title} {location}", config
            )

            resolve_now = bool(config.get("linkedin", {}).get("resolve_websites_on_import", False))
            if not website and resolve_now:
                website = resolve_company_website(company, location or "New Jersey")

            url = website or li_company or ""
            snippet_parts = [
                f"LinkedIn company import: {company}",
                f"DM: {person} ({title})" if person else "",
                f"Company LI: {li_company}" if li_company else "",
                f"Profile: {profile}" if profile else "",
            ]
            hit = RawHit(
                title=company,
                url=url or f"https://www.google.com/search?q={quote_plus(company + ' official website')}",
                snippet=" | ".join(p for p in snippet_parts if p),
                industry=industry_key,
                industry_label=industry_label,
                location_hint=location or "New Jersey",
                source="linkedin_csv",
                query="sales_nav_or_export",
                linkedin_company_url=li_company,
                decision_maker=person,
                decision_maker_title=title,
                decision_maker_profile_url=profile,
            )
            batch.append(hit)
            yield hit

    from ..checkpoint import get_checkpoint

    store = get_checkpoint()
    if store is not None and batch:
        store.save_hits_batch(batch, source="linkedin_csv", query=str(csv_path.name))
