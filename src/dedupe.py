"""Deduplicate discovery hits and ICP leads by company/domain."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .models import LeadCandidate, RawHit
from .utils import extract_domain


def normalize_company_name(name: str) -> str:
    text = (name or "").lower().strip()
    text = re.sub(r"[^\w\s&+-]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    for suffix in (
        " incorporated",
        " corporation",
        " company",
        " limited",
        " llc",
        " ltd",
        " inc",
        " corp",
        " co",
        " lp",
        " llp",
        " plc",
        " pllc",
    ):
        if text.endswith(suffix):
            text = text[: -len(suffix)].strip()
    return text


def hit_dedupe_key(hit: RawHit | dict[str, Any]) -> str:
    if isinstance(hit, RawHit):
        url = hit.url or ""
        title = hit.title or ""
    else:
        url = hit.get("url") or ""
        title = hit.get("title") or hit.get("company_name") or ""

    domain = extract_domain(url)
    # Ignore generic search placeholders as identity
    if domain in {"google.com", "bing.com", "duckduckgo.com", "yahoo.com"}:
        domain = ""
    name = normalize_company_name(title)
    if domain:
        return f"domain:{domain}"
    if name:
        return f"name:{name}"
    # last resort: normalized path-less URL host
    try:
        host = urlparse(url).netloc.lower().removeprefix("www.")
        if host:
            return f"host:{host}"
    except Exception:  # noqa: BLE001
        pass
    return f"url:{(url or '').lower()}"


def lead_dedupe_key(lead: LeadCandidate | dict[str, Any]) -> str:
    if isinstance(lead, LeadCandidate):
        domain = (lead.domain or extract_domain(lead.website) or "").lower()
        name = normalize_company_name(lead.company_name)
    else:
        domain = (lead.get("domain") or extract_domain(lead.get("website") or "") or "").lower()
        name = normalize_company_name(lead.get("company_name") or "")
    if domain and domain not in {"google.com", "bing.com", "linkedin.com"}:
        return f"domain:{domain}"
    if name:
        return f"name:{name}"
    return ""


def _hit_quality(hit: RawHit) -> tuple:
    """Higher is better — prefer DMs, longer snippets, non-search URLs."""
    domain = extract_domain(hit.url)
    real_site = 1 if domain and domain not in {"google.com", "bing.com", "duckduckgo.com"} else 0
    has_dm = 1 if hit.decision_maker else 0
    return (has_dm, real_site, len(hit.snippet or ""), len(hit.title or ""))


def dedupe_hits(hits: list[RawHit]) -> list[RawHit]:
    """Keep one hit per company/domain; merge useful fields onto the winner."""
    best: dict[str, RawHit] = {}
    order: list[str] = []
    name_to_key: dict[str, str] = {}

    def resolve_key(hit: RawHit) -> str:
        key = hit_dedupe_key(hit)
        name = normalize_company_name(hit.title)
        domain = extract_domain(hit.url)
        if domain in {"google.com", "bing.com", "duckduckgo.com", "yahoo.com"}:
            domain = ""
        # If we already stored this company under domain or name, reuse that key
        if name and name in name_to_key:
            return name_to_key[name]
        if key.startswith("domain:") and name:
            # also collapse any prior name-only entry into this domain key
            for existing_key, existing_hit in list(best.items()):
                if normalize_company_name(existing_hit.title) == name and existing_key != key:
                    return existing_key
        return key

    for hit in hits:
        key = resolve_key(hit)
        if not key or (key.startswith("url:") and len(key) < 8):
            continue
        name = normalize_company_name(hit.title)
        if name:
            name_to_key[name] = key

        if key not in best:
            best[key] = hit
            order.append(key)
            continue
        current = best[key]
        if _hit_quality(hit) > _hit_quality(current):
            merged = hit
            if not merged.decision_maker and current.decision_maker:
                merged = RawHit(
                    title=merged.title or current.title,
                    url=merged.url
                    if extract_domain(merged.url)
                    not in {"", "google.com", "bing.com", "duckduckgo.com"}
                    else current.url,
                    snippet=merged.snippet or current.snippet,
                    industry=merged.industry or current.industry,
                    industry_label=merged.industry_label or current.industry_label,
                    location_hint=merged.location_hint or current.location_hint,
                    source=f"{current.source}+{merged.source}"
                    if current.source != merged.source
                    else merged.source,
                    query=merged.query or current.query,
                    linkedin_company_url=merged.linkedin_company_url
                    or current.linkedin_company_url,
                    decision_maker=current.decision_maker,
                    decision_maker_title=current.decision_maker_title,
                    decision_maker_profile_url=current.decision_maker_profile_url,
                )
            best[key] = merged
            if name:
                name_to_key[name] = key
        else:
            if not current.decision_maker and hit.decision_maker:
                best[key] = RawHit(
                    title=current.title,
                    url=current.url
                    if extract_domain(current.url)
                    not in {"", "google.com", "bing.com", "duckduckgo.com"}
                    else hit.url,
                    snippet=current.snippet or hit.snippet,
                    industry=current.industry or hit.industry,
                    industry_label=current.industry_label or hit.industry_label,
                    location_hint=current.location_hint or hit.location_hint,
                    source=f"{current.source}+{hit.source}"
                    if current.source != hit.source
                    else current.source,
                    query=current.query or hit.query,
                    linkedin_company_url=current.linkedin_company_url
                    or hit.linkedin_company_url,
                    decision_maker=hit.decision_maker,
                    decision_maker_title=hit.decision_maker_title,
                    decision_maker_profile_url=hit.decision_maker_profile_url,
                )

    # Final pass: collapse leftover name/domain pairs that slipped through
    final: dict[str, RawHit] = {}
    final_order: list[str] = []
    by_name: dict[str, str] = {}
    for key in order:
        hit = best[key]
        name = normalize_company_name(hit.title)
        if name and name in by_name:
            existing_key = by_name[name]
            # keep higher quality
            if _hit_quality(hit) > _hit_quality(final[existing_key]):
                final[existing_key] = hit
            continue
        final[key] = hit
        final_order.append(key)
        if name:
            by_name[name] = key
    return [final[k] for k in final_order]


def dedupe_leads(leads: list[LeadCandidate]) -> list[LeadCandidate]:
    best: dict[str, LeadCandidate] = {}
    order: list[str] = []
    for lead in leads:
        key = lead_dedupe_key(lead)
        if not key:
            continue
        if key not in best:
            best[key] = lead
            order.append(key)
            continue
        current = best[key]
        if (lead.icp_score, bool(lead.decision_maker), len(lead.description or "")) > (
            current.icp_score,
            bool(current.decision_maker),
            len(current.description or ""),
        ):
            if not lead.decision_maker and current.decision_maker:
                lead.decision_maker = current.decision_maker
                lead.decision_maker_title = current.decision_maker_title
                lead.decision_maker_profile_url = current.decision_maker_profile_url
            if current.source and current.source not in (lead.source or ""):
                lead.source = f"{current.source}+{lead.source}"
            best[key] = lead
        else:
            if not current.decision_maker and lead.decision_maker:
                current.decision_maker = lead.decision_maker
                current.decision_maker_title = lead.decision_maker_title
                current.decision_maker_profile_url = lead.decision_maker_profile_url
            if lead.source and lead.source not in (current.source or ""):
                current.source = f"{current.source}+{lead.source}"
    return [best[k] for k in order]


def dedupe_lead_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    best: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for row in rows:
        key = lead_dedupe_key(row)
        if not key:
            continue
        if key not in best:
            best[key] = row
            order.append(key)
            continue
        cur = best[key]
        cur_score = int(cur.get("icp_score") or 0)
        new_score = int(row.get("icp_score") or 0)
        cur_dm = 1 if cur.get("decision_maker") else 0
        new_dm = 1 if row.get("decision_maker") else 0
        if (new_score, new_dm, len(row.get("description") or "")) > (
            cur_score,
            cur_dm,
            len(cur.get("description") or ""),
        ):
            if not row.get("decision_maker") and cur.get("decision_maker"):
                row = dict(row)
                row["decision_maker"] = cur.get("decision_maker")
                row["decision_maker_title"] = cur.get("decision_maker_title")
                row["decision_maker_profile_url"] = cur.get("decision_maker_profile_url")
            best[key] = row
    return [best[k] for k in order]
