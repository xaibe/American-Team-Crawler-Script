#!/usr/bin/env python3
"""
Push the latest ICP verification queue to the shared Google Sheet.

Uses checkpoint_leads.jsonl when present (full unique set), else the pending CSV/JSON.

Usage:
  python scripts/sync_to_google_sheets.py
  python scripts/sync_to_google_sheets.py --dry-run
  python scripts/sync_to_google_sheets.py --from output/icp_leads_pending_verification_FULL.json
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import yaml
from rich.console import Console

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.export import CSV_FIELDS  # noqa: E402
from src.google_sheets import sync_leads_to_google_sheets  # noqa: E402

console = Console()


def load_config() -> dict:
    with (ROOT / "config.yaml").open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_rows(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(path)

    if path.suffix.lower() == ".jsonl":
        rows = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            rows.append(json.loads(line))
        return rows

    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):
            return data
        raise ValueError(f"Expected a JSON array in {path}")

    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as f:
            return list(csv.DictReader(f))

    raise ValueError(f"Unsupported file type: {path.suffix}")


def default_source() -> Path:
    candidates = [
        ROOT / "output" / "checkpoint_leads.jsonl",
        ROOT / "output" / "icp_leads_pending_verification_FULL.json",
        ROOT / "output" / "icp_leads_pending_verification.json",
        ROOT / "output" / "icp_leads_pending_verification.csv",
    ]
    for path in candidates:
        if path.exists() and path.stat().st_size > 0:
            return path
    raise FileNotFoundError(
        "No local ICP export found. Run the crawler first, or pass --from PATH"
    )


def main() -> int:
    p = argparse.ArgumentParser(description="Sync ICP leads to the team Google Sheet")
    p.add_argument(
        "--from",
        dest="source",
        type=Path,
        default=None,
        help="CSV / JSON / JSONL to upload (default: latest checkpoint or FULL export)",
    )
    p.add_argument("--dry-run", action="store_true", help="Print what would sync")
    p.add_argument(
        "--force",
        action="store_true",
        help="Sync even if google_sheets.enabled is false",
    )
    args = p.parse_args()

    config = load_config()
    if args.force:
        config.setdefault("google_sheets", {})["enabled"] = True

    source = args.source or default_source()
    if not source.is_absolute():
        source = ROOT / source

    rows = load_rows(source)
    # Normalize to CSV field set
    normalized = []
    for row in rows:
        normalized.append({f: row.get(f, "") for f in CSV_FIELDS})

    console.print(f"[cyan]Source:[/cyan] {source} ({len(normalized)} rows)")
    result = sync_leads_to_google_sheets(normalized, config, dry_run=args.dry_run)
    if result.get("skipped") and result.get("reason") not in {"dry_run"}:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
