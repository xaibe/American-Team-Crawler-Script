"""Sync ICP verification queue to a shared Google Sheet for the team."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console

from .dedupe import normalize_company_name
from .export import CSV_FIELDS
from .utils import extract_domain

console = Console()

# Human-edited columns we never overwrite when merging
PRESERVE_FIELDS = (
    "keep_in_icp",
    "verified_by",
    "verified_at",
    "notes",
    "review_relates_to_company",
    "review_location_correct",
    "review_recent_enough",
    "review_genuine_change",
    "review_page_current",
)

DEFAULT_INDUSTRY_TABS = {
    "healthcare": "Healthcare",
    "logistics": "Logistics",
    "manufacturing": "Manufacturing",
    "professional_services": "Professional Services",
    "education": "Education",
}


def _root() -> Path:
    return Path(__file__).resolve().parents[1]


def _resolve_credentials(path: str | Path | None) -> Path | None:
    if not path:
        env = os.environ.get("GOOGLE_SHEETS_CREDENTIALS", "").strip()
        path = env or None
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute():
        p = _root() / p
    return p if p.exists() else None


def _row_key(row: dict[str, Any]) -> str:
    """Stable identity for merge: domain first, else normalized company name."""
    domain = (row.get("domain") or "").strip().lower()
    if not domain:
        domain = extract_domain(str(row.get("website") or ""))
    if domain and domain not in {"google.com", "bing.com", "duckduckgo.com", "yahoo.com"}:
        return f"domain:{domain}"
    name = normalize_company_name(str(row.get("company_name") or ""))
    return f"name:{name}" if name else ""


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return "; ".join(str(v) for v in value if v)
    if isinstance(value, dict):
        return "; ".join(f"{k}={v}" for k, v in value.items())
    return str(value)


def _rows_to_matrix(rows: list[dict[str, Any]], fields: list[str]) -> list[list[str]]:
    header = list(fields)
    body = [[_cell(r.get(f, "")) for f in fields] for r in rows]
    return [header, *body]


def _matrix_to_rows(matrix: list[list[Any]]) -> list[dict[str, str]]:
    if not matrix:
        return []
    header = [str(h).strip() for h in matrix[0]]
    out: list[dict[str, str]] = []
    for raw in matrix[1:]:
        if not any(str(c).strip() for c in raw):
            continue
        row = {
            header[i]: (str(raw[i]) if i < len(raw) and raw[i] is not None else "")
            for i in range(len(header))
        }
        out.append(row)
    return out


def _safe_sheet_title(name: str, *, max_len: int = 90) -> str:
    """Google Sheets forbids : \\ / ? * [ ] in tab titles."""
    cleaned = re.sub(r'[:\\/?*\[\]]+', " ", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip() or "Other"
    return cleaned[:max_len]


def industry_tab_name(row: dict[str, Any], config: dict) -> str:
    """Resolve which worksheet tab a lead belongs on."""
    gs_cfg = config.get("google_sheets", {})
    mapping = dict(DEFAULT_INDUSTRY_TABS)
    # Prefer labels / overrides from config
    for key, meta in (config.get("industries_detail") or {}).items():
        label = (meta or {}).get("label")
        if label:
            mapping[str(key)] = str(label)
    mapping.update(gs_cfg.get("industry_tabs") or {})

    key = str(row.get("industry") or "").strip().lower().replace(" ", "_")
    if key in mapping:
        return _safe_sheet_title(mapping[key])

    label = str(row.get("industry_label") or "").strip()
    if label:
        # Shorten long default labels for tabs
        short = {
            "Logistics & Transportation": "Logistics",
        }.get(label, label)
        return _safe_sheet_title(short)

    return "Other"


def group_rows_by_industry(
    rows: list[dict[str, Any]], config: dict
) -> dict[str, list[dict[str, Any]]]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[industry_tab_name(row, config)].append(row)
    return dict(grouped)


def _open_spreadsheet(config: dict):
    try:
        import gspread
        from google.oauth2.service_account import Credentials
    except ImportError as exc:
        raise RuntimeError(
            "Google Sheets deps missing. Run: pip install gspread google-auth"
        ) from exc

    gs_cfg = config.get("google_sheets", {})
    spreadsheet_id = (
        os.environ.get("GOOGLE_SHEETS_ID", "").strip()
        or str(gs_cfg.get("spreadsheet_id", "")).strip()
    )
    if not spreadsheet_id:
        raise RuntimeError(
            "Set google_sheets.spreadsheet_id in config.yaml or GOOGLE_SHEETS_ID in .env"
        )

    cred_path = _resolve_credentials(gs_cfg.get("credentials_json"))
    if cred_path is None:
        raise RuntimeError(
            "Google credentials not found. Put the service-account JSON at "
            "secrets/google_service_account.json (or set GOOGLE_SHEETS_CREDENTIALS)."
        )

    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds = Credentials.from_service_account_file(str(cred_path), scopes=scopes)
    client = gspread.authorize(creds)
    spreadsheet = client.open_by_key(spreadsheet_id)
    return spreadsheet, gs_cfg


def _get_or_create_worksheet(spreadsheet, title: str, *, rows: int = 2000, cols: int = 45):
    import gspread

    title = _safe_sheet_title(title)
    try:
        return spreadsheet.worksheet(title)
    except gspread.WorksheetNotFound:
        return spreadsheet.add_worksheet(title=title, rows=rows, cols=cols)


def merge_rows(
    existing: list[dict[str, str]],
    incoming: list[dict[str, Any]],
    *,
    fields: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Upsert incoming crawler rows into the team sheet.
    Preserves keep_in_icp / verified_* / notes / review_* when the team already filled them.
    """
    fields = fields or list(CSV_FIELDS)
    by_key: dict[str, dict[str, Any]] = {}
    order: list[str] = []

    for row in existing:
        key = _row_key(row)
        if not key:
            continue
        cleaned = {f: _cell(row.get(f, "")) for f in fields}
        by_key[key] = cleaned
        order.append(key)

    for lead_row in incoming:
        key = _row_key(lead_row)
        if not key:
            continue
        new_row = {f: _cell(lead_row.get(f, "")) for f in fields}
        if key in by_key:
            old = by_key[key]
            for f in PRESERVE_FIELDS:
                if str(old.get(f, "")).strip():
                    new_row[f] = old[f]
            by_key[key] = new_row
        else:
            by_key[key] = new_row
            order.append(key)

    rows = [by_key[k] for k in order if k in by_key]
    rows.sort(
        key=lambda r: (
            -_safe_int(r.get("icp_score")),
            normalize_company_name(str(r.get("company_name") or "")),
        )
    )
    return rows


def _safe_int(value: Any) -> int:
    try:
        return int(str(value).strip() or 0)
    except ValueError:
        return 0


def _write_worksheet(
    worksheet,
    rows: list[dict[str, Any]],
    *,
    mode: str,
    fields: list[str],
) -> tuple[list[dict[str, Any]], int]:
    """Merge/replace and write one worksheet. Returns (final_rows, existing_count)."""
    existing_matrix = worksheet.get_all_values()
    existing_rows = _matrix_to_rows(existing_matrix) if existing_matrix else []

    if mode == "replace":
        final_rows = [{f: _cell(r.get(f, "")) for f in fields} for r in rows]
    else:
        final_rows = merge_rows(existing_rows, rows, fields=fields)

    matrix = _rows_to_matrix(final_rows, fields)
    worksheet.clear()
    if matrix:
        worksheet.update(
            range_name="A1",
            values=matrix,
            value_input_option="USER_ENTERED",
        )
    try:
        worksheet.freeze(rows=1)
        worksheet.format("1:1", {"textFormat": {"bold": True}})
    except Exception:  # noqa: BLE001
        pass
    return final_rows, len(existing_rows)


def sync_leads_to_google_sheets(
    rows: list[dict[str, Any]],
    config: dict,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Push final ICP rows to the shared Google Sheet.

    When split_by_industry is true (default), writes one tab per industry
    (Healthcare, Logistics, Manufacturing, Professional Services, Education)
    and optionally a combined "All ICP Leads" tab.
    """
    gs_cfg = config.get("google_sheets", {})
    split = bool(gs_cfg.get("split_by_industry", True))
    write_combined = bool(gs_cfg.get("write_combined_tab", True))
    combined_name = (
        str(gs_cfg.get("worksheet", "All ICP Leads")).strip() or "All ICP Leads"
    )
    mode = str(gs_cfg.get("mode", "merge")).strip().lower()

    if dry_run:
        groups = group_rows_by_industry(rows, config) if split else {combined_name: rows}
        parts = ", ".join(f"{k}={len(v)}" for k, v in sorted(groups.items()))
        console.print(
            f"[cyan]Google Sheets dry-run:[/cyan] would sync {len(rows)} rows "
            f"-> {parts or combined_name}"
        )
        return {
            "skipped": True,
            "reason": "dry_run",
            "rows": len(rows),
            "tabs": {k: len(v) for k, v in groups.items()},
        }

    if not gs_cfg.get("enabled", False) and not os.environ.get("GOOGLE_SHEETS_ID"):
        console.print("[yellow]Google Sheets sync skipped[/yellow] (google_sheets.enabled=false)")
        return {"skipped": True, "reason": "disabled"}

    spreadsheet, gs_cfg = _open_spreadsheet(config)
    fields = list(CSV_FIELDS)
    tab_counts: dict[str, int] = {}
    preserved_total = 0
    total_final = 0

    # Ensure known industry tabs exist even if empty this run (stable team UX)
    ensure_tabs = list(gs_cfg.get("ensure_industry_tabs") or [])
    if not ensure_tabs and split:
        ensure_tabs = [
            industry_tab_name({"industry": k, "industry_label": v}, config)
            for k, v in DEFAULT_INDUSTRY_TABS.items()
        ]

    if split:
        grouped = group_rows_by_industry(rows, config)
        for tab in ensure_tabs:
            grouped.setdefault(tab, [])

        for tab_name, tab_rows in sorted(grouped.items()):
            ws = _get_or_create_worksheet(spreadsheet, tab_name)
            # Empty ensure-only tabs: still merge existing (don't wipe human data
            # with blank replace). If no incoming and no existing, write header only.
            if not tab_rows and mode != "replace":
                existing = ws.get_all_values()
                if existing:
                    tab_counts[tab_name] = max(0, len(existing) - 1)
                    continue
                ws.clear()
                ws.update(
                    range_name="A1",
                    values=[list(fields)],
                    value_input_option="USER_ENTERED",
                )
                tab_counts[tab_name] = 0
                continue

            final_rows, existing_n = _write_worksheet(
                ws, tab_rows, mode=mode, fields=fields
            )
            tab_counts[tab_name] = len(final_rows)
            preserved_total += existing_n
            total_final += len(final_rows)
            console.print(
                f"  [dim]tab[/dim] {tab_name}: {len(final_rows)} leads "
                f"(+{len(tab_rows)} this run)"
            )

        if write_combined:
            ws = _get_or_create_worksheet(spreadsheet, combined_name)
            final_rows, existing_n = _write_worksheet(
                ws, rows, mode=mode, fields=fields
            )
            tab_counts[combined_name] = len(final_rows)
            preserved_total += existing_n
            # Don't double-count total_final for status — use unique incoming set size
            console.print(
                f"  [dim]tab[/dim] {combined_name}: {len(final_rows)} leads (combined)"
            )
            total_final = len(final_rows)
    else:
        ws = _get_or_create_worksheet(spreadsheet, combined_name)
        final_rows, existing_n = _write_worksheet(ws, rows, mode=mode, fields=fields)
        tab_counts[combined_name] = len(final_rows)
        preserved_total = existing_n
        total_final = len(final_rows)

    # Sync Status tab
    try:
        status_name = str(gs_cfg.get("status_worksheet", "Sync Status")).strip()
        status_ws = _get_or_create_worksheet(spreadsheet, status_name, rows=40, cols=4)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        status_values = [
            ["Field", "Value"],
            ["Last sync (UTC)", now],
            ["Incoming this run", str(len(rows))],
            ["Unique on combined / total written", str(total_final)],
            ["Mode", mode],
            ["Split by industry", "yes" if split else "no"],
            ["Sheet URL", spreadsheet.url],
            ["", ""],
            ["Tab", "Rows"],
        ]
        for name, count in sorted(tab_counts.items()):
            if name == status_name:
                continue
            status_values.append([name, str(count)])
        status_ws.clear()
        status_ws.update(
            range_name="A1",
            values=status_values,
            value_input_option="USER_ENTERED",
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]Status tab update skipped:[/yellow] {exc}")

    url = spreadsheet.url
    console.print(
        f"[green]Google Sheets updated:[/green] {len(rows)} incoming across "
        f"{len(tab_counts)} tab(s) (mode={mode})\n  {url}"
    )
    return {
        "skipped": False,
        "url": url,
        "rows": total_final,
        "incoming": len(rows),
        "mode": mode,
        "tabs": tab_counts,
        "preserved_from_sheet": preserved_total,
    }


def sync_lead_candidates(leads: list[Any], config: dict, *, dry_run: bool = False) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    for lead in leads:
        if hasattr(lead, "to_row"):
            row = lead.to_row()
        else:
            row = dict(lead)
        row.setdefault("verified_by", "")
        row.setdefault("verified_at", "")
        row.setdefault("keep_in_icp", "")
        rows.append(row)
    return sync_leads_to_google_sheets(rows, config, dry_run=dry_run)


__all__ = [
    "sync_leads_to_google_sheets",
    "sync_lead_candidates",
    "merge_rows",
    "group_rows_by_industry",
    "industry_tab_name",
    "DEFAULT_INDUSTRY_TABS",
    "PRESERVE_FIELDS",
]
