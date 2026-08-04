"""Incremental checkpointing so long crawls don't lose progress on failure."""
from __future__ import annotations

import json
import threading
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.console import Console

from .csv_utils import write_csv, write_xlsx
from .dedupe import dedupe_lead_rows, hit_dedupe_key
from .export import CSV_FIELDS
from .models import LeadCandidate, RawHit

console = Console()

_CURRENT: CheckpointStore | None = None


def set_checkpoint(store: CheckpointStore | None) -> None:
    global _CURRENT
    _CURRENT = store


def get_checkpoint() -> CheckpointStore | None:
    return _CURRENT


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class CheckpointStore:
    """
    Persists unique discovery hits and unique enriched leads after each step.

    Files never intentionally keep duplicate companies/domains.
    """

    def __init__(self, config: dict, root: Path | None = None) -> None:
        out_cfg = config.get("output", {})
        base = Path(out_cfg.get("csv", "output/icp_leads_pending_verification.csv")).parent
        if root is not None and not base.is_absolute():
            base = root / base
        self.dir = base
        self.dir.mkdir(parents=True, exist_ok=True)

        self.hits_path = self.dir / "checkpoint_hits.jsonl"
        self.leads_path = self.dir / "checkpoint_leads.jsonl"
        self.progress_path = self.dir / "checkpoint_progress.json"
        self.csv_path = Path(out_cfg.get("csv", self.dir / "icp_leads_pending_verification.csv"))
        self.json_path = Path(out_cfg.get("json", self.dir / "icp_leads_pending_verification.json"))
        if root is not None:
            if not self.csv_path.is_absolute():
                self.csv_path = root / self.csv_path
            if not self.json_path.is_absolute():
                self.json_path = root / self.json_path

        self._lock = threading.Lock()
        self.hits: list[dict[str, Any]] = []
        self.leads: list[dict[str, Any]] = []
        self._hit_keys: dict[str, int] = {}  # key -> index in self.hits
        self._lead_keys: dict[str, int] = {}
        self.stats: dict[str, Any] = {
            "started_at": _utc_now(),
            "updated_at": _utc_now(),
            "searches_completed": 0,
            "hits_total": 0,
            "hits_skipped_dupes": 0,
            "leads_total": 0,
            "leads_updated": 0,
            "last_source": "",
            "last_query": "",
            "status": "running",
        }

        self.hits_path.write_text("", encoding="utf-8")
        self.leads_path.write_text("", encoding="utf-8")
        self._write_progress()

    def _rewrite_jsonl(self, path: Path, rows: list[dict[str, Any]]) -> None:
        with path.open("w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()

    def _write_hits_snapshot_csv(self) -> None:
        path = self.dir / "checkpoint_hits.csv"
        fields = [
            "saved_at",
            "source",
            "title",
            "url",
            "industry_label",
            "location_hint",
            "decision_maker",
            "decision_maker_title",
            "snippet",
            "query",
        ]
        write_csv(path, self.hits, fields)
        write_xlsx(
            self.dir / "checkpoint_hits.xlsx",
            self.hits,
            fields,
            sheet_name="Discovery Hits",
        )

    def _write_progress(self) -> None:
        self.stats["updated_at"] = _utc_now()
        self.stats["hits_total"] = len(self.hits)
        self.stats["leads_total"] = len(self.leads)
        with self.progress_path.open("w", encoding="utf-8") as f:
            json.dump(self.stats, f, indent=2)
            f.flush()

    def save_hits_batch(
        self,
        hits: list[RawHit],
        *,
        source: str,
        query: str,
    ) -> None:
        """Save hits after each search — skip duplicates by domain/company."""
        added = 0
        skipped = 0
        with self._lock:
            for hit in hits:
                key = hit_dedupe_key(hit)
                if not key:
                    skipped += 1
                    continue
                row = asdict(hit)
                row["saved_at"] = _utc_now()
                if key in self._hit_keys:
                    idx = self._hit_keys[key]
                    existing = self.hits[idx]
                    # Prefer row with decision maker / better URL
                    prefer_new = (1 if row.get("decision_maker") else 0, len(row.get("snippet") or "")) > (
                        1 if existing.get("decision_maker") else 0,
                        len(existing.get("snippet") or ""),
                    )
                    if prefer_new:
                        if not row.get("decision_maker") and existing.get("decision_maker"):
                            row["decision_maker"] = existing.get("decision_maker")
                            row["decision_maker_title"] = existing.get("decision_maker_title")
                            row["decision_maker_profile_url"] = existing.get(
                                "decision_maker_profile_url"
                            )
                        srcs = {existing.get("source"), row.get("source")} - {None, ""}
                        if len(srcs) > 1:
                            row["source"] = "+".join(sorted(srcs))
                        self.hits[idx] = row
                    else:
                        if not existing.get("decision_maker") and row.get("decision_maker"):
                            existing["decision_maker"] = row.get("decision_maker")
                            existing["decision_maker_title"] = row.get("decision_maker_title")
                            existing["decision_maker_profile_url"] = row.get(
                                "decision_maker_profile_url"
                            )
                            existing["saved_at"] = _utc_now()
                    skipped += 1
                    continue

                self._hit_keys[key] = len(self.hits)
                self.hits.append(row)
                added += 1

            self.stats["searches_completed"] = int(self.stats["searches_completed"]) + 1
            self.stats["hits_skipped_dupes"] = int(self.stats["hits_skipped_dupes"]) + skipped
            self.stats["last_source"] = source
            self.stats["last_query"] = query
            self._rewrite_jsonl(self.hits_path, self.hits)
            self._write_hits_snapshot_csv()
            self._write_progress()

        console.print(
            f"  [green]checkpoint[/green] +{added} new hits "
            f"({skipped} dupes skipped, total unique {len(self.hits)}) -> {self.hits_path.name}"
        )

    def save_lead(self, lead: LeadCandidate) -> None:
        """Save/replace one unique company lead (no duplicates in export files)."""
        from .dedupe import lead_dedupe_key

        with self._lock:
            row = lead.to_row()
            row["verified_by"] = ""
            row["verified_at"] = ""
            row["keep_in_icp"] = ""
            row["saved_at"] = _utc_now()
            key = lead_dedupe_key(lead)
            if not key:
                return

            if key in self._lead_keys:
                idx = self._lead_keys[key]
                existing = self.leads[idx]
                existing_score = int(existing.get("icp_score") or 0)
                new_score = int(row.get("icp_score") or 0)
                if new_score >= existing_score:
                    if not row.get("decision_maker") and existing.get("decision_maker"):
                        row["decision_maker"] = existing.get("decision_maker")
                        row["decision_maker_title"] = existing.get("decision_maker_title")
                        row["decision_maker_profile_url"] = existing.get(
                            "decision_maker_profile_url"
                        )
                    self.leads[idx] = row
                    self.stats["leads_updated"] = int(self.stats["leads_updated"]) + 1
                else:
                    # keep existing, maybe fill DM
                    if not existing.get("decision_maker") and row.get("decision_maker"):
                        existing["decision_maker"] = row.get("decision_maker")
                        existing["decision_maker_title"] = row.get("decision_maker_title")
                        existing["decision_maker_profile_url"] = row.get(
                            "decision_maker_profile_url"
                        )
                action = "updated"
            else:
                self._lead_keys[key] = len(self.leads)
                self.leads.append(row)
                action = "added"

            # Always rewrite unique leads file (never append duplicates)
            self.leads = dedupe_lead_rows(self.leads)
            self._lead_keys = {}
            for i, r in enumerate(self.leads):
                k = lead_dedupe_key(r)
                if k:
                    self._lead_keys[k] = i

            self._rewrite_jsonl(self.leads_path, self.leads)
            self._rewrite_pending_export()
            self._write_progress()

        console.print(
            f"  [green]checkpoint[/green] lead {action} "
            f"(unique {len(self.leads)}) -> {self.csv_path.name}"
        )

    def _rewrite_pending_export(self) -> None:
        self.csv_path.parent.mkdir(parents=True, exist_ok=True)
        rows = dedupe_lead_rows(self.leads)
        rows = sorted(rows, key=lambda r: int(r.get("icp_score") or 0), reverse=True)
        self.leads = rows
        write_csv(self.csv_path, rows, CSV_FIELDS)
        write_xlsx(
            self.csv_path.with_suffix(".xlsx"),
            rows,
            CSV_FIELDS,
            sheet_name="ICP Leads",
        )
        with self.json_path.open("w", encoding="utf-8") as f:
            json.dump(rows, f, indent=2, ensure_ascii=False)
            f.flush()

    def mark_complete(self) -> None:
        with self._lock:
            self.stats["status"] = "completed"
            self.stats["finished_at"] = _utc_now()
            self._write_progress()

    def mark_failed(self, error: str) -> None:
        with self._lock:
            self.stats["status"] = "failed"
            self.stats["error"] = error[:500]
            self.stats["finished_at"] = _utc_now()
            self._write_progress()
            if self.leads:
                self._rewrite_pending_export()
