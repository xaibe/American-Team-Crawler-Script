"""Sync ICP verification queue to a shared Google Sheet for the team."""
from __future__ import annotations

import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console

from .dedupe import normalize_company_name
from .export import CSV_FIELDS
from .utils import extract_domain

console = Console()

# Human-edited columns we never overwrite when merging
PRESERVE_FIELDS = ("keep_in_icp", "verified_by", "verified_at", "notes")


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


def _open_worksheet(config: dict):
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

    sheet_name = str(gs_cfg.get("worksheet", "ICP Leads")).strip() or "ICP Leads"
    try:
        worksheet = spreadsheet.worksheet(sheet_name)
    except gspread.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(title=sheet_name, rows=2000, cols=40)

    return spreadsheet, worksheet, gs_cfg


def merge_rows(
    existing: list[dict[str, str]],
    incoming: list[dict[str, Any]],
    *,
    fields: list[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Upsert incoming crawler rows into the team sheet.
    Preserves keep_in_icp / verified_* / notes when the team already filled them.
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

    # Prefer higher ICP score at the top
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


def sync_leads_to_google_sheets(
    rows: list[dict[str, Any]],
    config: dict,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    """
    Push final ICP rows to the shared Google Sheet.

    Default mode is merge: update company data, keep team verification columns.
    """
    gs_cfg = config.get("google_sheets", {})
    if not gs_cfg.get("enabled", False) and not os.environ.get("GOOGLE_SHEETS_ID"):
        console.print("[yellow]Google Sheets sync skipped[/yellow] (google_sheets.enabled=false)")
        return {"skipped": True, "reason": "disabled"}

    if dry_run:
        console.print(
        f"[cyan]Google Sheets dry-run:[/cyan] would sync {len(rows)} rows "
        f"-> sheet {gs_cfg.get('spreadsheet_id', '(from env)')}"
        )
        return {"skipped": True, "reason": "dry_run", "rows": len(rows)}

    spreadsheet, worksheet, gs_cfg = _open_worksheet(config)
    mode = str(gs_cfg.get("mode", "merge")).strip().lower()
    fields = list(CSV_FIELDS)

    existing_matrix = worksheet.get_all_values()
    existing_rows = _matrix_to_rows(existing_matrix) if existing_matrix else []

    if mode == "replace":
        final_rows = [{f: _cell(r.get(f, "")) for f in fields} for r in rows]
    else:
        final_rows = merge_rows(existing_rows, rows, fields=fields)

    matrix = _rows_to_matrix(final_rows, fields)

    worksheet.clear()
    # Batch update is much faster than cell-by-cell
    worksheet.update(
        range_name="A1",
        values=matrix,
        value_input_option="USER_ENTERED",
    )

    # Freeze header + light formatting
    try:
        worksheet.freeze(rows=1)
        worksheet.format("1:1", {"textFormat": {"bold": True}})
    except Exception:  # noqa: BLE001
        pass

    # Tiny status tab so the team can see last sync
    try:
        import gspread

        status_name = str(gs_cfg.get("status_worksheet", "Sync Status")).strip()
        try:
            status_ws = spreadsheet.worksheet(status_name)
        except gspread.WorksheetNotFound:
            status_ws = spreadsheet.add_worksheet(title=status_name, rows=20, cols=4)
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        status_ws.clear()
        status_ws.update(
            range_name="A1",
            values=[
                ["Field", "Value"],
                ["Last sync (UTC)", now],
                ["Rows on sheet", str(len(final_rows))],
                ["Incoming this run", str(len(rows))],
                ["Mode", mode],
                ["Sheet URL", spreadsheet.url],
            ],
            value_input_option="USER_ENTERED",
        )
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]Status tab update skipped:[/yellow] {exc}")

    url = spreadsheet.url
    console.print(
        f"[green]Google Sheets updated:[/green] {len(final_rows)} unique leads "
        f"(mode={mode})\n  {url}"
    )
    return {
        "skipped": False,
        "url": url,
        "rows": len(final_rows),
        "incoming": len(rows),
        "mode": mode,
        "preserved_from_sheet": len(existing_rows),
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


# Re-export for scripts that already have lead keys
__all__ = [
    "sync_leads_to_google_sheets",
    "sync_lead_candidates",
    "merge_rows",
    "PRESERVE_FIELDS",
]
