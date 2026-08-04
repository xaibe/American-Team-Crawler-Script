from __future__ import annotations

import json
from pathlib import Path

from .csv_utils import write_csv
from .models import LeadCandidate


CSV_FIELDS = [
    "status",
    "icp_score",
    "qa_flags",
    "company_name",
    "website",
    "domain",
    "industry",
    "industry_label",
    "location_hint",
    "registration_year",
    "decision_maker",
    "decision_maker_title",
    "decision_maker_profile_url",
    "linkedin_company_url",
    "emails",
    "phones",
    "mid_market_hints",
    "tech_hints",
    "likely_projects",
    "description",
    "snippet",
    "source",
    "source_url",
    "http_status",
    "was_redirected",
    "score_breakdown",
    "notes",
    "review_relates_to_company",
    "review_location_correct",
    "review_recent_enough",
    "review_genuine_change",
    "review_page_current",
    "verified_by",
    "verified_at",
    "keep_in_icp",
]


def export_leads(leads: list[LeadCandidate], config: dict) -> tuple[Path, Path, Path]:
    from .csv_utils import write_xlsx_sheets
    from .dedupe import dedupe_leads
    from .google_sheets import DEFAULT_INDUSTRY_TABS, group_rows_by_industry, industry_tab_name

    out_cfg = config.get("output", {})
    csv_path = Path(out_cfg.get("csv", "output/icp_leads_pending_verification.csv"))
    json_path = Path(out_cfg.get("json", "output/icp_leads_pending_verification.json"))
    template_path = Path(
        out_cfg.get("verified_template", "output/icp_leads_verified_template.csv")
    )
    xlsx_path = Path(
        out_cfg.get("xlsx", str(csv_path.with_suffix(".xlsx")))
    )

    csv_path.parent.mkdir(parents=True, exist_ok=True)

    unique_leads = dedupe_leads(leads)
    rows = []
    for lead in unique_leads:
        row = lead.to_row()
        row["verified_by"] = ""
        row["verified_at"] = ""
        row["keep_in_icp"] = ""
        rows.append(row)

    write_csv(csv_path, rows, CSV_FIELDS)

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2, ensure_ascii=False)

    # Local Excel: one tab per industry (+ All ICP Leads overview)
    sheets = group_rows_by_industry(rows, config)
    for key, label in DEFAULT_INDUSTRY_TABS.items():
        tab = industry_tab_name(
            {"industry": key, "industry_label": label}, config
        )
        sheets.setdefault(tab, [])
    # Combined overview first in workbook order
    ordered = {"All ICP Leads": rows}
    for name in sorted(sheets.keys()):
        ordered[name] = sheets[name]
    write_xlsx_sheets(xlsx_path, ordered, CSV_FIELDS)

    if not template_path.exists():
        write_csv(template_path, [], CSV_FIELDS)

    return csv_path, json_path, template_path
