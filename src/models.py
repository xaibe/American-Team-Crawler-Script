from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class LeadCandidate:
    company_name: str
    website: str
    domain: str
    industry: str
    industry_label: str
    location_hint: str = ""
    source: str = ""
    source_url: str = ""
    snippet: str = ""
    description: str = ""
    emails: list[str] = field(default_factory=list)
    phones: list[str] = field(default_factory=list)
    tech_hints: list[str] = field(default_factory=list)
    mid_market_hints: list[str] = field(default_factory=list)
    likely_projects: list[str] = field(default_factory=list)
    linkedin_company_url: str = ""
    decision_maker: str = ""
    decision_maker_title: str = ""
    decision_maker_profile_url: str = ""
    icp_score: int = 0
    score_breakdown: dict[str, int] = field(default_factory=dict)
    status: str = "pending_verification"
    notes: str = ""
    # Automated QA / validity
    qa_flags: list[str] = field(default_factory=list)
    http_status: int | None = None
    was_redirected: bool = False
    registration_year: int | None = None
    # Human review checklist (blank or needs_check / yes / no)
    review_relates_to_company: str = ""
    review_location_correct: str = ""
    review_recent_enough: str = ""
    review_genuine_change: str = ""
    review_page_current: str = ""

    def to_row(self) -> dict[str, Any]:
        row = asdict(self)
        row["emails"] = "; ".join(self.emails)
        row["phones"] = "; ".join(self.phones)
        row["tech_hints"] = "; ".join(self.tech_hints)
        row["mid_market_hints"] = "; ".join(self.mid_market_hints)
        row["likely_projects"] = "; ".join(self.likely_projects)
        row["qa_flags"] = "; ".join(self.qa_flags)
        row["http_status"] = "" if self.http_status is None else str(self.http_status)
        row["was_redirected"] = "yes" if self.was_redirected else ""
        row["registration_year"] = (
            "" if self.registration_year is None else str(self.registration_year)
        )
        row["score_breakdown"] = "; ".join(
            f"{k}={v}" for k, v in self.score_breakdown.items()
        )
        return row


@dataclass
class RawHit:
    title: str
    url: str
    snippet: str
    industry: str
    industry_label: str
    location_hint: str
    source: str
    query: str = ""
    linkedin_company_url: str = ""
    decision_maker: str = ""
    decision_maker_title: str = ""
    decision_maker_profile_url: str = ""
