from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterator

from ..models import RawHit


def discover_from_seeds(seed_csv: Path, config: dict) -> Iterator[RawHit]:
    """
    Optional manual seed list.
    CSV columns: company_name, website, industry, location
    industry must be one of: healthcare, logistics, manufacturing, professional_services, education
    """
    if not seed_csv.exists():
        return

    detail = config.get("industries_detail", {})
    with seed_csv.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            website = (row.get("website") or "").strip()
            company = (row.get("company_name") or "").strip()
            industry = (row.get("industry") or "").strip().lower().replace(" ", "_")
            location = (row.get("location") or "").strip()
            if not website:
                continue
            label = detail.get(industry, {}).get("label", industry or "Unknown")
            yield RawHit(
                title=company or website,
                url=website if website.startswith("http") else f"https://{website}",
                snippet=f"Seeded account: {company}",
                industry=industry or "healthcare",
                industry_label=label,
                location_hint=location,
                source="seed_csv",
                query="seed",
            )
