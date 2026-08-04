"""Automated quality / validity checks for ICP leads (private-sector rules)."""
from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any
from urllib.parse import urlparse

from .dedupe import normalize_company_name
from .geo import active_locations, active_state_abbrevs, location_blob_matches
from .models import LeadCandidate
from .utils import extract_domain

GENERIC_DESC_PATTERNS = [
    r"^welcome to (our|my) (website|site)",
    r"coming soon",
    r"under construction",
    r"lorem ipsum",
    r"placeholder",
    r"this (site|page|website) is (currently )?(being )?(built|updated)",
    r"parked domain",
    r"domain for sale",
    r"buy this domain",
    r"default web page",
    r"apache2? (ubuntu )?default",
    r"it works!",
]

SUSPICIOUS_DOMAIN_HINTS = [
    "blogspot.",
    "wordpress.com",
    "wixsite.com",
    "weebly.com",
    "squarespace.com",
    "godaddysites.com",
    "sites.google.com",
    "notion.site",
    "carrd.co",
    "github.io",
    "netlify.app",
    "vercel.app",
    "webflow.io",
    "myshopify.com",
    "tumblr.com",
    "substack.com",
    "medium.com",
    "linktr.ee",
    "bit.ly",
    "tinyurl.com",
]

PARKED_CONTENT = [
    "domain is for sale",
    "this domain may be for sale",
    "buy this domain",
    "parked free",
    "godaddy parking",
    "sedo domain",
    "hugedomains",
]

GOV_CONTENT_HINTS = [
    r"\b(?:department of|agency of|municipal|township of|city of|borough of)\b",
    r"\b(?:.gov|state of new jersey|state of new york)\b",
    r"\bfederal (?:agency|government)\b",
]

DATE_RE = re.compile(
    r"\b(?:(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\s+\d{1,2},?\s+)?(20\d{2})\b"
    r"|\b(20\d{2})[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b"
    r"|\b(0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])[-/](20\d{2})\b",
    re.I,
)

FOUNDED_RE = re.compile(
    r"\b(?:founded|est\.?|established|incorporated|formed|registered|"
    r"started|since)\s+(?:in\s+)?(20(?:2[4-9]|3\d))\b",
    re.I,
)

TRIGGER_CLAIM_WORDS = [
    "expansion",
    "expanding",
    "acquisition",
    "acquired",
    "merger",
    "funding",
    "hiring",
    "opened",
    "opens",
    "new facility",
    "digital transformation",
    "cloud migration",
    "erp",
]


def _is_suspicious_domain(domain: str) -> bool:
    d = (domain or "").lower()
    if not d:
        return True
    return any(h in d for h in SUSPICIOUS_DOMAIN_HINTS)


def _generic_description(text: str) -> bool:
    t = (text or "").strip().lower()
    if len(t) < 40:
        return True
    return any(re.search(p, t) for p in GENERIC_DESC_PATTERNS)


def _extract_years(text: str) -> list[int]:
    years: list[int] = []
    for m in DATE_RE.finditer(text or ""):
        for g in m.groups():
            if g and re.fullmatch(r"20\d{2}", g):
                years.append(int(g))
    return years


def extract_registration_year(text: str) -> int | None:
    m = FOUNDED_RE.search(text or "")
    if m:
        return int(m.group(1))
    return None


def company_name_matches_page(company: str, page_title: str, domain: str) -> bool:
    """Loose match: normalized company vs page title / domain stem."""
    c = normalize_company_name(company)
    if not c:
        return False
    title_n = normalize_company_name(page_title or "")
    stem = normalize_company_name((domain or "").split(".")[0].replace("-", " "))
    if title_n and (c in title_n or title_n in c):
        return True
    if stem and (c in stem or stem in c or _token_overlap(c, stem) >= 0.5):
        return True
    if title_n and _token_overlap(c, title_n) >= 0.5:
        return True
    return False


def _token_overlap(a: str, b: str) -> float:
    ta = {t for t in a.split() if len(t) > 2}
    tb = {t for t in b.split() if len(t) > 2}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(len(ta), len(tb))


def claim_supported(snippet: str, page_text: str) -> bool:
    """If snippet asserts a trigger, page body should echo related language."""
    sn = (snippet or "").lower()
    claims = [w for w in TRIGGER_CLAIM_WORDS if w in sn]
    if not claims:
        return True
    body = (page_text or "").lower()
    if not body or len(body) < 80:
        return False
    return any(w in body for w in claims)


def apply_quality_checks(
    lead: LeadCandidate,
    config: dict,
    *,
    page_text: str = "",
    page_title: str = "",
    http_status: int | None = None,
    redirected: bool = False,
    final_domain: str = "",
) -> LeadCandidate:
    """
    Attach qa_flags / qa_notes and adjust status hints.
    Does not drop leads — flags them for human review.
    """
    qa_cfg = config.get("quality", {})
    if not qa_cfg.get("enabled", True):
        return lead

    flags: list[str] = []
    today = date.today()
    text_blob = " ".join(
        [
            lead.description or "",
            lead.snippet or "",
            page_text or "",
            lead.notes or "",
        ]
    )

    # Missing source URL
    if not (lead.source_url or "").strip():
        flags.append("missing_source_url")

    # HTTP errors / redirects
    if http_status is not None and http_status >= 400:
        flags.append("page_http_error")
    if redirected:
        flags.append("page_redirected")
    if final_domain and lead.domain and final_domain != lead.domain:
        flags.append("redirect_domain_mismatch")

    # Empty / generic descriptions
    if _generic_description(lead.description) and _generic_description(lead.snippet):
        flags.append("empty_or_generic_description")
    if any(p in text_blob.lower() for p in PARKED_CONTENT):
        flags.append("parked_or_dummy_site")

    # Suspicious / unapproved domains
    if _is_suspicious_domain(lead.domain):
        flags.append("suspicious_domain")
    if re.search(r"\.(gov|mil)(/|$)", (lead.website or "").lower()):
        flags.append("government_domain")
    if any(re.search(p, text_blob, re.I) for p in GOV_CONTENT_HINTS):
        # Soft flag — private hospitals can say "department of"
        if "government_domain" not in flags and lead.source != "bids":
            flags.append("possible_government_content")

    # Company-name mismatch
    if lead.company_name and (
        page_title or lead.domain
    ) and not company_name_matches_page(lead.company_name, page_title, lead.domain):
        flags.append("company_name_mismatch")

    # Location correctness
    loc_text = f"{lead.location_hint} {text_blob}"
    if lead.location_hint and not location_blob_matches(loc_text, config):
        # Only flag if page has *some* US state language that contradicts
        other_states = ["pennsylvania", "connecticut", "massachusetts", "california", "texas", "florida"]
        primary = [x.lower() for x in active_locations(config)]
        if any(s in text_blob.lower() for s in other_states if s not in primary):
            flags.append("location_mismatch")
    elif not location_blob_matches(loc_text, config) and lead.source not in {
        "linkedin_csv",
        "linkedin_live",
        "seed_csv",
    }:
        flags.append("location_unconfirmed")

    # Dates — future / invalid / stale
    years = _extract_years(text_blob)
    future_years = [y for y in years if y > today.year]
    if future_years:
        flags.append("future_publication_date")

    reg_year = extract_registration_year(text_blob)
    if reg_year:
        lead.registration_year = reg_year
        if reg_year > today.year:
            flags.append("invalid_registration_year")

    # Stale indexed pages (news/jobs especially): only ancient copyright years
    copyright_years = [
        int(m.group(1))
        for m in re.finditer(r"©\s*(20\d{2})", text_blob)
    ]
    max_age = int(qa_cfg.get("stale_copyright_year_max_age", 5))
    if copyright_years and max(copyright_years) < today.year - max_age:
        flags.append("possibly_stale_page")

    # Claims without supporting page text
    if not claim_supported(lead.snippet, page_text or lead.description):
        flags.append("claim_without_supporting_text")

    # Missing website for non-LinkedIn
    if not (lead.website or "").strip() and not lead.source.startswith("linkedin"):
        flags.append("missing_website")

    # Human review checklist (blank for team to fill; pre-filled hints)
    lead.review_relates_to_company = ""
    lead.review_location_correct = ""
    lead.review_recent_enough = ""
    lead.review_genuine_change = ""
    lead.review_page_current = ""

    # Soft hints based on flags
    if "location_mismatch" in flags or "location_unconfirmed" in flags:
        lead.review_location_correct = "needs_check"
    if "possibly_stale_page" in flags or "future_publication_date" in flags:
        lead.review_page_current = "needs_check"
        lead.review_recent_enough = "needs_check"
    if "claim_without_supporting_text" in flags:
        lead.review_genuine_change = "needs_check"
    if "company_name_mismatch" in flags:
        lead.review_relates_to_company = "needs_check"

    lead.qa_flags = sorted(set(flags))
    if flags:
        note = "qa=" + ",".join(lead.qa_flags)
        lead.notes = (lead.notes + " | " if lead.notes else "") + note
        # High-severity → needs_qa status hint (still pending_verification for export)
        severe = {
            "page_http_error",
            "parked_or_dummy_site",
            "government_domain",
            "suspicious_domain",
            "company_name_mismatch",
            "future_publication_date",
        }
        if severe & set(flags):
            lead.status = "needs_qa"

    # Persist enrich metadata
    if http_status is not None:
        lead.http_status = http_status
    if redirected:
        lead.was_redirected = True

    return lead


def qa_penalty(flags: list[str], config: dict) -> int:
    """Score deduction for QA issues (applied in scoring)."""
    weights = config.get("quality", {}).get(
        "flag_penalties",
        {
            "page_http_error": 25,
            "parked_or_dummy_site": 30,
            "government_domain": 40,
            "suspicious_domain": 20,
            "company_name_mismatch": 15,
            "location_mismatch": 15,
            "empty_or_generic_description": 10,
            "claim_without_supporting_text": 10,
            "future_publication_date": 15,
            "possibly_stale_page": 8,
            "missing_source_url": 5,
            "missing_website": 10,
            "redirect_domain_mismatch": 8,
            "location_unconfirmed": 5,
            "possible_government_content": 5,
            "page_redirected": 2,
            "invalid_registration_year": 10,
        },
    )
    return sum(int(weights.get(f, 5)) for f in flags)


def review_checklist_fields() -> list[str]:
    return [
        "review_relates_to_company",
        "review_location_correct",
        "review_recent_enough",
        "review_genuine_change",
        "review_page_current",
    ]
