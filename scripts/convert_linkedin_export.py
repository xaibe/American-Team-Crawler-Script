#!/usr/bin/env python3
"""
Convert LinkedIn Scrapper Help / NestJS exports → ICP import CSV.

Handles columns from:
  - nestjs-scraper ExportService (name, current_company, current_title, …)
  - Python app export_service (same core fields)
  - voyager / enriched variants

Usage:
  python scripts/convert_linkedin_export.py path/to/export.csv
  python scripts/convert_linkedin_export.py --latest
  python scripts/convert_linkedin_export.py --latest --industry healthcare
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DEFAULT_EXPORT_DIRS = [
    ROOT / "Linkedin Scrapper Help" / "nestjs-scraper" / "data" / "exports",
    ROOT / "Linkedin Scrapper Help" / "app" / "data" / "exports",
    ROOT / "Linkedin Scrapper Help" / "data" / "exports",
]

# Not mid-market private-sector ICP targets (playbook)
DEFAULT_EXCLUDE_COMPANIES = {
    "tata consultancy services",
    "tcs",
    "infosys",
    "wipro",
    "accenture",
    "deloitte",
    "deloitte consulting",
    "ey",
    "ernst & young",
    "kpmg",
    "pwc",
    "pricewaterhousecoopers",
    "ibm",
    "cognizant",
    "capgemini",
    "hcl",
    "hcl technologies",
    "microsoft",
    "google",
    "amazon",
    "apple",
    "meta",
    "oracle",
    "sap",
    "salesforce",
    "linkedin",
    "self-employed",
    "freelance",
    "freelancer",
    "independent consultant",
    "n/a",
    "none",
    "retired",
    # Common enterprise / non mid-market noise from consultant exports
    "novartis",
    "mercedes-benz",
    "mercedes-benz usa",
    "newmont",
    "newmont mining",
    "newmont mining corporation",
    "servicenow",
    "nielseniq",
    "nielsen",
    "yash technologies",
    "yash technologies inc",
    "medline industries",
    "medline industries lp",
    "apple",
}

NORTHEAST_HINTS = (
    "new jersey",
    " nj",
    ", nj",
    "new york",
    " ny",
    ", ny",
    "pennsylvania",
    " pa",
    ", pa",
    "connecticut",
    " ct",
    ", ct",
    "massachusetts",
    " ma",
    ", ma",
    "northeast",
    "philadelphia",
    "newark",
    "jersey city",
    "hoboken",
    "princeton",
    "edison",
    "paramus",
    "bridgewater",
    "morristown",
    "albany",
    "buffalo",
    "rochester",
    "boston",
    "hartford",
)


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").strip())


def _company_key(name: str) -> str:
    k = _norm(name).lower()
    k = re.sub(r"[^\w\s&+-]", "", k)
    for suffix in (
        " inc",
        " llc",
        " ltd",
        " limited",
        " corp",
        " corporation",
        " company",
        " co",
        " plc",
        " lp",
        " llp",
    ):
        if k.endswith(suffix):
            k = k[: -len(suffix)].strip()
    return k


def _parse_company_from_experiences(experiences: str) -> str:
    """Pick first 'Title @ Company' segment."""
    if not experiences:
        return ""
    for part in experiences.split("|"):
        part = part.strip()
        if " @ " in part:
            company = part.split(" @ ", 1)[1]
            company = re.sub(r"\s*\([^)]*\)\s*$", "", company).strip()
            if company:
                return company
    return ""


def _parse_company_from_headline(headline: str) -> tuple[str, str]:
    """Return (title, company) from 'Role at Company' headlines."""
    h = _norm(headline)
    for sep in (" at ", " @ ", " | "):
        if sep in h.lower():
            # case-insensitive split
            idx = h.lower().find(sep)
            title = h[:idx].strip()
            company = h[idx + len(sep) :].strip()
            # drop trailing location-ish bits
            company = re.split(r"\s[|•·]\s", company)[0].strip()
            if company:
                return title, company
    return "", ""


def _split_name(full: str) -> tuple[str, str]:
    parts = _norm(full).split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def _location_score(location: str, prefer_northeast: bool) -> int:
    loc = f" {(_norm(location)).lower()} "
    if any(h in loc for h in NORTHEAST_HINTS):
        return 2
    if not prefer_northeast:
        return 1
    if location.strip():
        return 0  # known non-NE location
    return 1  # unknown


def find_latest_export(extra_dirs: list[Path] | None = None) -> Path | None:
    dirs = list(DEFAULT_EXPORT_DIRS)
    if extra_dirs:
        dirs.extend(extra_dirs)
    files: list[Path] = []
    for d in dirs:
        if not d.exists():
            continue
        files.extend(d.glob("*.csv"))
    # Prefer voyager_enriched / enriched over raw search dumps
    files = [f for f in files if f.is_file() and not f.name.endswith(".progress.json")]
    if not files:
        return None

    def rank(p: Path) -> tuple:
        name = p.name.lower()
        quality = 0
        if "voyager_enriched" in name:
            quality = 3
        elif "enriched" in name:
            quality = 2
        elif "progress" in name:
            quality = -1
        return (quality, p.stat().st_mtime)

    files.sort(key=rank, reverse=True)
    return files[0]


def convert_export(
    input_csv: Path,
    output_csv: Path,
    *,
    industry_hint: str = "",
    prefer_northeast: bool = True,
    exclude_companies: set[str] | None = None,
    min_company_len: int = 2,
) -> dict:
    exclude = { _company_key(x) for x in (exclude_companies or DEFAULT_EXCLUDE_COMPANIES) }

    with input_csv.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    # Aggregate by company — keep best decision-maker row
    by_company: dict[str, dict] = {}
    stats = defaultdict(int)
    stats["input_rows"] = len(rows)

    for row in rows:
        name = _norm(row.get("name") or "")
        title = _norm(row.get("current_title") or "")
        company = _norm(row.get("current_company") or "")
        headline = _norm(row.get("headline") or "")
        location = _norm(row.get("location") or row.get("work_location") or "")
        profile = _norm(row.get("profile_url") or "")
        experiences = _norm(row.get("experiences") or row.get("last_5_roles") or "")
        matched = _norm(row.get("matched_keyword") or "")
        try:
            score = float(row.get("score") or 0)
        except ValueError:
            score = 0.0

        if not company:
            company = _parse_company_from_experiences(experiences)
        if not company:
            ht, hc = _parse_company_from_headline(headline)
            company = hc
            title = title or ht

        if not company or len(company) < min_company_len:
            stats["skipped_no_company"] += 1
            continue

        ckey = _company_key(company)
        if not ckey or ckey in exclude:
            stats["skipped_excluded_company"] += 1
            continue

        loc_score = _location_score(location, prefer_northeast)
        if prefer_northeast and loc_score == 0:
            stats["skipped_non_northeast"] += 1
            continue

        first, last = _split_name(name)
        industry = industry_hint or matched or ""

        candidate = {
            "Company Name": company,
            "Website": "",
            "Company LinkedIn URL": "",
            "Company Location": location,
            "Industry": industry,
            "First Name": first,
            "Last Name": last,
            "Title": title or headline,
            "Profile URL": profile,
            "Matched Keyword": matched,
            "Source Score": score,
            "Location Score": loc_score,
        }

        prev = by_company.get(ckey)
        if prev is None:
            by_company[ckey] = candidate
            stats["companies_kept"] += 1
            continue

        # Prefer NE location, then higher scraper score, then has title
        prev_rank = (prev["Location Score"], prev["Source Score"], 1 if prev["Title"] else 0)
        new_rank = (loc_score, score, 1 if candidate["Title"] else 0)
        if new_rank > prev_rank:
            by_company[ckey] = candidate
            stats["companies_updated"] += 1

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "Company Name",
        "Website",
        "Company LinkedIn URL",
        "Company Location",
        "Industry",
        "First Name",
        "Last Name",
        "Title",
        "Profile URL",
        "Matched Keyword",
    ]
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        # Sort: NE first, then score
        ordered = sorted(
            by_company.values(),
            key=lambda r: (r["Location Score"], r["Source Score"], r["Company Name"]),
            reverse=True,
        )
        for r in ordered:
            writer.writerow(r)

    stats["output_companies"] = len(ordered)
    stats["output_path"] = str(output_csv)
    return dict(stats)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Convert LinkedIn scraper export → ICP CSV")
    p.add_argument("input", nargs="?", type=Path, help="Path to NestJS/help export CSV")
    p.add_argument(
        "--latest",
        action="store_true",
        help="Use newest enriched export from Linkedin Scrapper Help folders",
    )
    p.add_argument(
        "--out",
        type=Path,
        default=ROOT / "data" / "linkedin_from_scraper.csv",
        help="Output ICP import CSV",
    )
    p.add_argument(
        "--industry",
        default="",
        help="Force industry label (e.g. healthcare) when export has none",
    )
    p.add_argument(
        "--allow-all-locations",
        action="store_true",
        help="Do not filter to Northeast-ish locations",
    )
    p.add_argument(
        "--keep-megavendors",
        action="store_true",
        help="Do not exclude TCS/Accenture/Deloitte/etc.",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    input_path = args.input
    if args.latest or input_path is None:
        input_path = find_latest_export()
        if not input_path:
            print("No scraper export CSV found. Pass a path or run a search export first.")
            return 1
        print(f"Using latest export: {input_path}")

    if not input_path.exists():
        print(f"Input not found: {input_path}")
        return 1

    exclude = None if args.keep_megavendors else DEFAULT_EXCLUDE_COMPANIES
    stats = convert_export(
        input_path,
        args.out,
        industry_hint=args.industry,
        prefer_northeast=not args.allow_all_locations,
        exclude_companies=exclude,
    )
    print(
        f"Converted {stats['input_rows']} people rows -> "
        f"{stats['output_companies']} unique companies\n"
        f"  skipped no company: {stats.get('skipped_no_company', 0)}\n"
        f"  skipped excluded:   {stats.get('skipped_excluded_company', 0)}\n"
        f"  skipped non-NE:     {stats.get('skipped_non_northeast', 0)}\n"
        f"Output: {stats['output_path']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
