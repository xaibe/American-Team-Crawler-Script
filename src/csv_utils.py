"""CSV / Excel cell formatting helpers — keep text inside its own column."""
from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any, Iterable, Sequence


def sanitize_cell(value: Any, *, max_len: int = 8000) -> str:
    """
    Normalize a cell so Excel/Sheets keep it in one column:
    - collapse newlines/tabs (they break row layout in some viewers)
    - strip control characters
    - keep as plain string
    """
    if value is None:
        return ""
    text = str(value)
    text = text.replace("\r\n", " ").replace("\n", " ").replace("\r", " ")
    text = text.replace("\t", " ")
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
    text = re.sub(r" +", " ", text).strip()
    if len(text) > max_len:
        text = text[: max_len - 1].rstrip() + "…"
    return text


def sanitize_row(row: dict[str, Any], fieldnames: Sequence[str]) -> dict[str, str]:
    return {key: sanitize_cell(row.get(key, "")) for key in fieldnames}


def write_csv(
    path: Path,
    rows: Iterable[dict[str, Any]],
    fieldnames: Sequence[str],
) -> Path:
    """
    Write Excel-friendly CSV:
    - UTF-8 with BOM (Excel on Windows opens unicode correctly)
    - QUOTE_ALL so commas/quotes never spill into the next column
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    clean_rows = [sanitize_row(r, fieldnames) for r in rows]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(fieldnames),
            extrasaction="ignore",
            quoting=csv.QUOTE_ALL,
            quotechar='"',
            doublequote=True,
        )
        writer.writeheader()
        writer.writerows(clean_rows)
        f.flush()
    return path


def write_xlsx(
    path: Path,
    rows: Iterable[dict[str, Any]],
    fieldnames: Sequence[str],
    *,
    sheet_name: str = "ICP Leads",
) -> Path | None:
    """
    Write .xlsx with wrap-text + expanded column widths so long text
    stays visible inside its cell instead of overlapping neighbors.
    """
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font
        from openpyxl.utils import get_column_letter
    except ImportError:
        return None

    path.parent.mkdir(parents=True, exist_ok=True)
    clean_rows = [sanitize_row(r, fieldnames) for r in rows]

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]

    header_font = Font(bold=True)
    header_align = Alignment(wrap_text=True, vertical="center", horizontal="center")
    cell_align = Alignment(wrap_text=True, vertical="top")

    for col, name in enumerate(fieldnames, start=1):
        cell = ws.cell(row=1, column=col, value=name)
        cell.font = header_font
        cell.alignment = header_align

    for r_idx, row in enumerate(clean_rows, start=2):
        for c_idx, name in enumerate(fieldnames, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=row.get(name, ""))
            cell.alignment = cell_align

    # Expand each column to fit content (capped so the sheet stays usable)
    for col, name in enumerate(fieldnames, start=1):
        max_len = len(str(name))
        for row in clean_rows:
            val = row.get(name, "")
            # For wrapped long text, width based on a reasonable line length
            sample = val if len(val) < 60 else val[:60]
            max_len = max(max_len, len(sample))
        # description / snippet get a wider default
        if name in {"description", "snippet", "notes", "likely_projects"}:
            width = min(max(max_len + 2, 40), 60)
        elif name in {"website", "source_url", "decision_maker_profile_url", "linkedin_company_url"}:
            width = min(max(max_len + 2, 28), 45)
        else:
            width = min(max(max_len + 2, 12), 35)
        ws.column_dimensions[get_column_letter(col)].width = width

    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    # Comfortable row height for wrapped header
    ws.row_dimensions[1].height = 30

    wb.save(path)
    return path
