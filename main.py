#!/usr/bin/env python3
"""
American Team LLC — ICP Lead Crawler

Multi-source discovery (playbook):
  web | jobs | news | bids | tech | linkedin | seeds

Usage:
  python main.py --sources all --industry healthcare --dry-run
  python main.py --sources jobs,news --industry logistics
  python main.py --sources web,bids,tech --limit 40
  python main.py --sources linkedin --linkedin-csv data/linkedin_from_scraper.csv
  python main.py --sources linkedin --linkedin-live --industry healthcare
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml
from rich.console import Console
from rich.table import Table

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.dedupe import dedupe_hits, dedupe_leads
from src.enrich import enrich_hits
from src.export import export_leads
from src.sources.bids_discovery import discover_from_bids
from src.sources.jobs_discovery import discover_from_jobs
from src.sources.linkedin_csv import discover_from_linkedin_csv
from src.sources.linkedin_live import discover_from_linkedin_live
from src.sources.news_discovery import discover_from_news
from src.sources.search_discovery import discover_from_search
from src.sources.seed_directories import discover_from_seeds
from src.sources.tech_discovery import discover_from_tech

console = Console()

ALL_SOURCES = ("web", "jobs", "news", "bids", "tech", "linkedin", "seeds", "new_biz")


def load_config(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def parse_sources(raw: str | None, legacy_flags: argparse.Namespace) -> set[str]:
    if raw:
        parts = {p.strip().lower() for p in raw.split(",") if p.strip()}
        if "all" in parts:
            return set(ALL_SOURCES)
        unknown = parts - set(ALL_SOURCES)
        if unknown:
            raise SystemExit(f"Unknown sources: {', '.join(sorted(unknown))}. Use: {', '.join(ALL_SOURCES)}, all")
        return parts

    # Legacy flag compatibility
    if legacy_flags.seeds_only:
        return {"seeds"}
    if legacy_flags.linkedin_only:
        src = {"linkedin"}
        if legacy_flags.seeds:
            src.add("seeds")
        return src

    # Default: playbook mix without live LinkedIn (CSV optional)
    return {"web", "jobs", "news", "bids", "tech", "seeds", "new_biz"}


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(
        description="ICP multi-source lead crawler for American Team LLC",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Sources:\n"
            "  web       Company website discovery (DuckDuckGo)\n"
            "  jobs      Hiring signals (IT roles = budget)\n"
            "  news      Expansion / funding / M&A / press\n"
            "  bids      BidNet / DemandStar / SAM.gov\n"
            "  tech      Legacy stack / modernization clues\n"
            "  new_biz   Companies formed/registered 2025–2026\n"
            "  linkedin  Sales Nav CSV and/or live decision-maker search\n"
            "  seeds     Manual seed_accounts.csv\n"
            "  all       Everything above\n"
        ),
    )
    p.add_argument("--config", type=Path, default=ROOT / "config.yaml")
    p.add_argument(
        "--sources",
        default=None,
        help="Comma-separated sources (or 'all'). Default: web,jobs,news,bids,tech,seeds,new_biz",
    )
    p.add_argument(
        "--industry",
        action="append",
        choices=[
            "healthcare",
            "logistics",
            "manufacturing",
            "professional_services",
            "education",
        ],
        help="Limit to one or more industries (repeatable)",
    )
    p.add_argument(
        "--geo",
        choices=["primary", "expand"],
        default=None,
        help="Geography phase: primary=NJ+NY only (default); expand=add PA/CT/MA",
    )
    p.add_argument(
        "--seeds",
        type=Path,
        default=ROOT / "data" / "seed_accounts.csv",
        help="Optional seed CSV of known accounts",
    )
    p.add_argument("--seeds-only", action="store_true", help="(legacy) Only seeds")
    p.add_argument(
        "--linkedin-csv",
        type=Path,
        default=None,
        help="Sales Navigator / LinkedIn / scraper export CSV",
    )
    p.add_argument(
        "--linkedin-live",
        action="store_true",
        help="Live LinkedIn decision-maker search (cookie or help API)",
    )
    p.add_argument(
        "--linkedin-only",
        action="store_true",
        help="(legacy) Only LinkedIn sources",
    )
    p.add_argument("--limit", type=int, default=0, help="Max leads to export (0=all)")
    p.add_argument("--min-score", type=int, default=None)
    p.add_argument("--dry-run", action="store_true", help="Discover only; no enrichment")
    p.add_argument("--max-enrich", type=int, default=None)
    p.add_argument(
        "--sync-sheets",
        action="store_true",
        help="Force sync final leads to the team Google Sheet",
    )
    p.add_argument(
        "--no-sync-sheets",
        action="store_true",
        help="Skip Google Sheets sync even if enabled in config",
    )
    return p.parse_args()


def collect_hits(args: argparse.Namespace, config: dict, sources: set[str]) -> list:
    hits = []

    if "web" in sources:
        hits.extend(list(discover_from_search(config, args.industry)))
    if "jobs" in sources:
        hits.extend(list(discover_from_jobs(config, args.industry)))
    if "news" in sources:
        hits.extend(list(discover_from_news(config, args.industry)))
    if "bids" in sources:
        hits.extend(list(discover_from_bids(config, args.industry)))
    if "tech" in sources:
        hits.extend(list(discover_from_tech(config, args.industry)))
    if "new_biz" in sources:
        from src.sources.new_biz_discovery import discover_from_new_biz

        hits.extend(list(discover_from_new_biz(config, args.industry)))
    if "seeds" in sources:
        hits.extend(list(discover_from_seeds(args.seeds, config)))

    if "linkedin" in sources:
        li_csv = args.linkedin_csv
        if li_csv is None:
            default_csv = ROOT / config.get("linkedin", {}).get(
                "default_csv", "data/linkedin_sales_nav_export.csv"
            )
            # Prefer converted scraper export if present
            converted = ROOT / "data" / "linkedin_from_scraper.csv"
            if converted.exists():
                li_csv = converted
            elif default_csv.exists():
                li_csv = default_csv
        if li_csv is not None and Path(li_csv).exists():
            hits.extend(list(discover_from_linkedin_csv(Path(li_csv), config)))
        elif args.linkedin_csv is not None:
            console.print(f"[yellow]LinkedIn CSV not found:[/yellow] {args.linkedin_csv}")

        if args.linkedin_live or config.get("linkedin", {}).get("enabled"):
            config.setdefault("linkedin", {})["enabled"] = True
            hits.extend(
                list(
                    discover_from_linkedin_live(
                        config, args.industry, project_root=ROOT
                    )
                )
            )

    before = len(hits)
    unique = dedupe_hits(hits)
    if before != len(unique):
        console.print(
            f"[cyan]Deduped discovery:[/cyan] {before} -> {len(unique)} unique companies"
        )
    return unique


def main() -> int:
    args = parse_args()
    config = load_config(args.config)
    sources = parse_sources(args.sources, args)

    if args.geo:
        config.setdefault("icp", {})["geo_phase"] = args.geo
    if args.min_score is not None:
        config.setdefault("scoring", {})["min_score_to_export"] = args.min_score
    if args.max_enrich is not None:
        config.setdefault("crawler", {})["max_pages_to_enrich"] = args.max_enrich

    from src.checkpoint import CheckpointStore, set_checkpoint
    from src.geo import active_locations

    store = CheckpointStore(config, root=ROOT)
    set_checkpoint(store)

    geo_phase = config.get("icp", {}).get("geo_phase", "primary")
    locs = ", ".join(active_locations(config))

    console.rule("[bold]American Team LLC — ICP Crawler")
    console.print(f"Sources: [cyan]{', '.join(sorted(sources))}[/cyan]")
    console.print(f"Geography ([cyan]{geo_phase}[/cyan]): {locs}")
    console.print(
        f"[dim]Checkpoints → {store.hits_path.name}, {store.leads_path.name}, "
        f"{store.progress_path.name} (saved after every search / enrich)[/dim]"
    )

    try:
        raw_hits = collect_hits(args, config, sources)

        if not raw_hits:
            console.print(
                "[red]No hits found.[/red] Try --sources all --dry-run, "
                "or add --linkedin-csv / --linkedin-live."
            )
            store.mark_failed("no hits found")
            return 1

        console.print(f"Discovered [bold]{len(raw_hits)}[/bold] raw hits")
        console.print(
            f"[dim]Raw hits already on disk: {store.hits_path}[/dim]"
        )

        if args.dry_run:
            table = Table(title="Dry-run discovery sample")
            table.add_column("Source")
            table.add_column("Industry")
            table.add_column("Title / Company")
            table.add_column("URL / DM")
            for hit in raw_hits[:40]:
                extra = hit.decision_maker or hit.url
                table.add_row(
                    hit.source,
                    hit.industry_label,
                    hit.title[:40],
                    (extra or "")[:50],
                )
            console.print(table)
            console.print(
                "[yellow]Dry-run complete — discovery checkpoint kept; "
                "no enrichment.[/yellow]"
            )
            store.mark_complete()
            return 0

        leads = enrich_hits(raw_hits, config)
        scored = dedupe_leads(list(leads))

        # Optional: drop severe QA failures (gov/parked/http error/suspicious)
        qa_cfg = config.get("quality", {})
        if qa_cfg.get("drop_severe"):
            severe = set(qa_cfg.get("severe_flags", []))
            before_qa = len(scored)
            scored = [l for l in scored if not (severe & set(l.qa_flags or []))]
            if before_qa != len(scored):
                console.print(
                    f"[cyan]QA drop:[/cyan] {before_qa} -> {len(scored)} "
                    f"(removed severe flags)"
                )

        min_score = int(config.get("scoring", {}).get("min_score_to_export", 40))
        scored = [l for l in scored if l.icp_score >= min_score]
        scored.sort(key=lambda l: l.icp_score, reverse=True)

        # Full set goes to Google Sheets; --limit only trims the local export files
        sheet_leads = list(scored)
        if args.limit and args.limit > 0:
            scored = scored[: args.limit]

        if not sheet_leads:
            console.print(
                "[yellow]No leads passed the minimum ICP score — "
                f"partial checkpoint kept at {store.csv_path}[/yellow]"
            )
            store.mark_failed("no leads above min score")
            return 1

        csv_path, json_path, template_path = export_leads(scored, config)
        store.mark_complete()

        should_sync = (
            args.sync_sheets
            or (
                config.get("google_sheets", {}).get("enabled", False)
                and not args.no_sync_sheets
            )
        )
        if should_sync:
            from src.google_sheets import sync_lead_candidates

            if args.sync_sheets:
                config.setdefault("google_sheets", {})["enabled"] = True
            sync_lead_candidates(sheet_leads, config, dry_run=False)

        table = Table(
            title=f"Top ICP candidates ({len(scored)} ready for local review)"
        )
        table.add_column("Score", justify="right")
        table.add_column("Company")
        table.add_column("Industry")
        table.add_column("Source")
        table.add_column("Website")
        for lead in scored[:20]:
            table.add_row(
                str(lead.icp_score),
                lead.company_name[:28],
                lead.industry_label[:16],
                lead.source[:12],
                lead.website[:38],
            )
        console.print(table)

        xlsx_path = csv_path.with_suffix(".xlsx")
        console.print(
            f"\n[green]Exported verification queue (local):[/green]\n"
            f"  Excel: {xlsx_path}\n"
            f"  CSV:   {csv_path}\n"
            f"  JSON:  {json_path}\n"
            f"  Hits checkpoint: {store.hits_path}\n"
            f"  Leads checkpoint: {store.leads_path}"
        )
        if should_sync:
            console.print(
                "\n[cyan]Next step:[/cyan] Review the Google Sheet, "
                "set keep_in_icp=yes/no."
            )
        else:
            console.print(
                "\n[cyan]Next step:[/cyan] Open the Excel file, review rows, "
                "set keep_in_icp=yes/no and fill review_* columns. "
                "(Google Sheets sync is off.)"
            )
        return 0
    except KeyboardInterrupt:
        store.mark_failed("interrupted by user")
        console.print(
            f"\n[yellow]Interrupted — progress saved:[/yellow]\n"
            f"  {store.hits_path}\n  {store.leads_path}\n  {store.csv_path}"
        )
        return 130
    except Exception as exc:  # noqa: BLE001
        store.mark_failed(str(exc))
        console.print(
            f"\n[red]Crawler failed:[/red] {exc}\n"
            f"[yellow]Partial data kept at:[/yellow]\n"
            f"  {store.hits_path}\n  {store.leads_path}\n  {store.csv_path}"
        )
        raise
    finally:
        set_checkpoint(None)


if __name__ == "__main__":
    raise SystemExit(main())
