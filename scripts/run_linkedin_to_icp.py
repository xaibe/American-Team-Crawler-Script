#!/usr/bin/env python3
"""
One command: LinkedIn Scrapper Help export → ICP verification queue.

Steps:
  1. Find latest NestJS/help CSV (or use --input)
  2. Convert to company-level ICP CSV
  3. Run main.py --linkedin-only on that CSV

Usage:
  python scripts/run_linkedin_to_icp.py
  python scripts/run_linkedin_to_icp.py --latest --industry healthcare
  python scripts/run_linkedin_to_icp.py --input path/to/export.csv --limit 40
  python scripts/run_linkedin_to_icp.py --dry-run
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.convert_linkedin_export import (  # noqa: E402
    DEFAULT_EXCLUDE_COMPANIES,
    convert_export,
    find_latest_export,
)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="LinkedIn scraper export → ICP pipeline")
    p.add_argument("--input", type=Path, default=None, help="Scraper export CSV")
    p.add_argument("--latest", action="store_true", help="Auto-pick newest export")
    p.add_argument(
        "--converted",
        type=Path,
        default=ROOT / "data" / "linkedin_from_scraper.csv",
        help="Intermediate company CSV path",
    )
    p.add_argument("--industry", default="", help="Force industry on converted rows")
    p.add_argument("--allow-all-locations", action="store_true")
    p.add_argument("--keep-megavendors", action="store_true")
    p.add_argument("--limit", type=int, default=0)
    p.add_argument("--min-score", type=int, default=30)
    p.add_argument("--max-enrich", type=int, default=50)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument(
        "--convert-only",
        action="store_true",
        help="Stop after writing company CSV (do not run crawler)",
    )
    return p.parse_args()


def main() -> int:
    args = parse_args()
    input_path = args.input
    if args.latest or input_path is None:
        input_path = find_latest_export()
        if not input_path:
            print(
                "No LinkedIn scraper export found under Linkedin Scrapper Help/**/data/exports.\n"
                "Run a search in the NestJS/Python scraper first, or pass --input."
            )
            return 1

    print(f"[1/3] Source export: {input_path}", flush=True)
    stats = convert_export(
        input_path,
        args.converted,
        industry_hint=args.industry,
        prefer_northeast=not args.allow_all_locations,
        exclude_companies=set() if args.keep_megavendors else DEFAULT_EXCLUDE_COMPANIES,
    )
    print(
        f"[2/3] Converted -> {stats['output_companies']} companies @ {args.converted}\n"
        f"       skipped: no_company={stats.get('skipped_no_company', 0)}, "
        f"excluded={stats.get('skipped_excluded_company', 0)}, "
        f"non_NE={stats.get('skipped_non_northeast', 0)}",
        flush=True,
    )

    if stats["output_companies"] == 0:
        print(
            "No ICP companies left after filters. Try --allow-all-locations "
            "or --keep-megavendors, or run a decision-maker search (CIO/IT Director) "
            "instead of consultant keywords.",
            flush=True,
        )
        return 1

    if args.convert_only:
        print("Convert-only complete.", flush=True)
        return 0

    cmd = [
        sys.executable,
        str(ROOT / "main.py"),
        "--linkedin-only",
        "--linkedin-csv",
        str(args.converted),
        "--min-score",
        str(args.min_score),
        "--max-enrich",
        str(args.max_enrich),
    ]
    if args.limit:
        cmd.extend(["--limit", str(args.limit)])
    if args.dry_run:
        cmd.append("--dry-run")
    if args.industry in {
        "healthcare",
        "logistics",
        "manufacturing",
        "professional_services",
        "education",
    }:
        cmd.extend(["--industry", args.industry])

    print(f"[3/3] Running ICP crawler:\n  {' '.join(cmd)}", flush=True)
    return subprocess.call(cmd, cwd=str(ROOT))


if __name__ == "__main__":
    raise SystemExit(main())
