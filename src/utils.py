from __future__ import annotations

import re
from urllib.parse import urlparse

import tldextract

BLOCKED_TLDS = {"gov", "edu", "mil"}


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    parsed = urlparse(url)
    scheme = parsed.scheme or "https"
    netloc = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/") or ""
    # Prefer homepage for company identity
    if path.count("/") > 2:
        path = ""
    return f"{scheme}://{netloc}{path}"


def extract_domain(url: str) -> str:
    ext = tldextract.extract(url)
    if not ext.domain or not ext.suffix:
        return ""
    return f"{ext.domain}.{ext.suffix}".lower()


def is_blocked_domain(domain: str, blocklist: list[str]) -> bool:
    domain = (domain or "").lower()
    if not domain:
        return True
    for blocked in blocklist:
        b = blocked.lower().lstrip(".")
        if domain == b or domain.endswith("." + b):
            return True
    suffix = domain.rsplit(".", 1)[-1]
    if suffix in BLOCKED_TLDS:
        return True
    return False


def clean_company_name(title: str, domain: str = "") -> str:
    name = (title or "").strip()
    # Common SERP title suffixes
    name = re.split(r"\s[\|\-–—:]\s", name)[0].strip()
    junk = [
        "Official Website",
        "Home",
        "Homepage",
        "About Us",
        "Contact",
        "LinkedIn",
        "Facebook",
    ]
    for j in junk:
        name = re.sub(rf"\b{re.escape(j)}\b", "", name, flags=re.I).strip(" -|:")
    if len(name) < 2 and domain:
        base = domain.split(".")[0]
        name = base.replace("-", " ").title()
    return name[:120]


EMAIL_RE = re.compile(
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"
)
PHONE_RE = re.compile(
    r"(?:\+?1[-.\s]?)?(?:\(?\d{3}\)?[-.\s]?)\d{3}[-.\s]?\d{4}"
)

MID_MARKET_PATTERNS = [
    (r"\b(?:founded|est\.?|established)\s+(?:in\s+)?(19|20)\d{2}\b", "founded_year"),
    (r"\b\d{2,4}\+?\s+(?:employees|team members|associates|professionals)\b", "employee_mention"),
    (r"\b(?:mid[- ]sized|midmarket|mid-market)\b", "mid_market_word"),
    (r"\b(?:headquarters|hq|based in)\b.{0,40}\b(?:NJ|NY|PA|CT|MA|New Jersey|New York)\b", "hq_location"),
    (r"\b(?:locations?|offices|facilities|warehouses|clinics)\b", "multi_site_hint"),
    (r"\b(?:growing|expansion|expanding|acquisition|acquired)\b", "growth_hint"),
]

TECH_HINT_PATTERNS = [
    (r"\b(?:wordpress|drupal|joomla|wix|squarespace)\b", "cms"),
    (r"\b(?:salesforce|dynamics|hubspot|sap|oracle|netsuite|epicor|infor)\b", "business_system"),
    (r"\b(?:aws|azure|google cloud|hybrid cloud)\b", "cloud"),
    (r"\blegacy\b", "legacy_mention"),
]


def extract_emails(text: str, domain: str = "") -> list[str]:
    found = EMAIL_RE.findall(text or "")
    cleaned = []
    for e in found:
        el = e.lower()
        if any(x in el for x in ("example.com", "sentry.io", "wixpress", "cloudflare")):
            continue
        if domain and domain.split(".")[0] not in el and not el.endswith(domain):
            # keep generic info@ etc on same site domain preference later
            pass
        cleaned.append(el)
    # prefer same-domain emails first
    cleaned = sorted(set(cleaned), key=lambda e: (0 if domain and e.endswith(domain) else 1, e))
    return cleaned[:5]


def extract_phones(text: str) -> list[str]:
    phones = PHONE_RE.findall(text or "")
    uniq = []
    for p in phones:
        digits = re.sub(r"\D", "", p)
        if len(digits) < 10:
            continue
        if p not in uniq:
            uniq.append(p.strip())
    return uniq[:3]


def find_pattern_hits(text: str, patterns: list[tuple[str, str]]) -> list[str]:
    hits = []
    blob = text or ""
    for pattern, label in patterns:
        if re.search(pattern, blob, flags=re.I):
            hits.append(label)
    return hits
