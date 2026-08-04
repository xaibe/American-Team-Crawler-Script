from __future__ import annotations

from .models import LeadCandidate


LOCATION_TERMS = [
    "new jersey",
    "new york",
    "pennsylvania",
    "connecticut",
    "massachusetts",
    " northeast",
    " nj",
    " ny",
    " pa",
    " ct",
    " ma",
    ", nj",
    ", ny",
    ", pa",
]


def score_lead(lead: LeadCandidate, config: dict) -> LeadCandidate:
    weights = config.get("scoring", {}).get("weights", {})
    breakdown: dict[str, int] = {}

    text = " ".join(
        [
            lead.company_name,
            lead.location_hint,
            lead.snippet,
            lead.description,
            lead.source_url,
        ]
    ).lower()

    # Location — prefer active geo phase (NJ/NY primary by default)
    from .geo import active_locations, active_state_abbrevs

    loc_w = int(weights.get("location_match", 30))
    loc_names = [x.lower() for x in active_locations(config)]
    loc_abbr = [x.lower() for x in active_state_abbrevs(config)]
    if any(term in text for term in loc_names) or any(
        f" {a} " in f" {text} " or f", {a}" in text for a in loc_abbr
    ):
        breakdown["location_match"] = loc_w
    elif lead.location_hint:
        breakdown["location_match"] = max(10, loc_w // 2)
    else:
        breakdown["location_match"] = 0

    # Industry — already tagged by discovery query
    ind_w = int(weights.get("industry_match", 30))
    industry_cfg = config.get("industries_detail", {}).get(lead.industry, {})
    keywords = [k.lower() for k in industry_cfg.get("keywords", [])]
    if lead.industry:
        keyword_hit = any(k in text for k in keywords)
        breakdown["industry_match"] = ind_w if keyword_hit or lead.snippet else ind_w - 5
    else:
        breakdown["industry_match"] = 0

    # Real company site (enriched description / title)
    site_w = int(weights.get("real_company_site", 20))
    if lead.description and len(lead.description) > 80:
        breakdown["real_company_site"] = site_w
    elif lead.website:
        breakdown["real_company_site"] = site_w // 2
    else:
        breakdown["real_company_site"] = 0

    # Mid-market hints
    mm_w = int(weights.get("mid_market_hints", 10))
    if lead.mid_market_hints:
        breakdown["mid_market_hints"] = mm_w
    else:
        breakdown["mid_market_hints"] = 0

    # Contact present
    contact_w = int(weights.get("contact_present", 10))
    if lead.emails or lead.phones:
        breakdown["contact_present"] = contact_w
    else:
        breakdown["contact_present"] = 0

    # LinkedIn decision-maker present (playbook multi-thread signal)
    if lead.decision_maker or lead.source.startswith("linkedin"):
        breakdown["linkedin_signal"] = 5

    # Trigger-source bonuses (playbook: hiring / change / bids / tech debt)
    source_bonus = {
        "jobs": 8,
        "news": 7,
        "bids": 9,
        "tech": 6,
        "web": 2,
        "linkedin_csv": 5,
        "linkedin_live": 5,
        "seed_csv": 4,
        "new_biz": 10,
    }
    bonus = source_bonus.get(lead.source, 0)
    if bonus:
        breakdown["source_signal"] = bonus

    # New registration years (2025–2026) are high-priority signals
    if lead.registration_year and lead.registration_year >= 2025:
        breakdown["new_registration"] = 12

    # Automated QA penalties
    from .quality import qa_penalty

    penalty = qa_penalty(lead.qa_flags or [], config)
    if penalty:
        breakdown["qa_penalty"] = -min(penalty, 50)

    lead.score_breakdown = breakdown
    lead.icp_score = max(0, sum(breakdown.values()))

    # Attach likely projects from config
    lead.likely_projects = list(industry_cfg.get("likely_projects", []))
    return lead
