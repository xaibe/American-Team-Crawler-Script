# ICP Lead Crawler — American Team LLC

Multi-source crawler that finds **private-sector** mid-market companies matching the SDR Playbook ICP, enriches their websites, runs quality checks, scores fit, and exports a **pending verification** queue (CSV / Excel / optional Google Sheet).

**Rules (full):** [docs/RULES_BOOK.md](docs/RULES_BOOK.md)  
**Team walkthrough (PPTX):** [docs/American_Team_LLC_SDR_Pipeline_Team_Guide_v2.pptx](docs/American_Team_LLC_SDR_Pipeline_Team_Guide_v2.pptx)

---

## Quick start

**Requirements:** Python 3.10+ (3.11+ recommended), Windows / macOS / Linux.

```bash
git clone https://github.com/xaibe/American-Team-Crawler-Script.git
cd American-Team-Crawler-Script

python -m venv .venv

# Windows PowerShell
.\.venv\Scripts\Activate.ps1

# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
```

### First dry run (discovery only, no website fetches)

```bash
python main.py --industry healthcare --geo primary --dry-run
```

### Full enrich + local export (NJ & NY)

```bash
python main.py --industry healthcare --geo primary --limit 40 --no-sync-sheets
```

Open results in:

- `output/icp_leads_pending_verification.xlsx` (best for Excel)
- `output/icp_leads_pending_verification.csv`
- Live checkpoints while the run is in progress (see below)

---

## What this project is (and isn’t)

| Is | Isn’t |
|---|---|
| Discovery + scoring + verification queue | A guaranteed employee-count / CRM dump |
| Private-sector ICP focused (NJ/NY first) | A government lead scraper |
| Human-in-the-loop (`keep_in_icp`) | Auto-send outreach |

---

## ICP at a glance

| Field | Rule |
|---|---|
| Geography | **NJ & NY first** (`--geo primary`); then PA / CT / MA (`--geo expand`) |
| Size | ~50–1,000 employees (verify manually) |
| Industries | Healthcare, Logistics, Manufacturing, Professional Services, Education |
| Sector | Private only — filters `.gov`, blogs, parked / dummy sites |

---

## Project layout

```
American-Team-Crawler-Script/
├── main.py                 # CLI entrypoint
├── config.yaml             # ICP, sources, QA, scoring, Sheets
├── requirements.txt
├── .env.example            # Optional LinkedIn / Sheets overrides
├── data/
│   ├── seed_accounts.csv               # Optional manual seeds
│   └── linkedin_sales_nav_export.csv   # Example CSV shape
├── src/                    # Crawler library
│   ├── sources/            # web, jobs, news, bids, tech, new_biz, linkedin, seeds
│   ├── enrich.py
│   ├── quality.py          # Automated QA flags
│   ├── scoring.py
│   ├── geo.py
│   ├── export.py
│   └── google_sheets.py    # Optional team sheet sync
├── scripts/
│   ├── convert_linkedin_export.py
│   ├── run_linkedin_to_icp.py
│   ├── sync_to_google_sheets.py
│   └── build_sdr_presentation.py
├── docs/
│   ├── RULES_BOOK.md
│   └── *.pptx
├── output/                 # Created at runtime (gitignored)
└── secrets/                # Place Google service-account JSON here (gitignored)
```

---

## Common commands

```bash
# Geography
python main.py --geo primary --industry logistics --dry-run
python main.py --geo expand --industry manufacturing

# Choose sources (default: web,jobs,news,bids,tech,seeds,new_biz)
python main.py --sources jobs,news --industry healthcare --dry-run
python main.py --sources new_biz --industry education --geo primary
python main.py --sources all --industry healthcare --limit 40 --no-sync-sheets

# Seeds only
python main.py --sources seeds

# LinkedIn CSV import
python main.py --sources linkedin --linkedin-csv data/linkedin_sales_nav_export.csv --no-sync-sheets

# Skip or force Google Sheet sync
python main.py --industry healthcare --no-sync-sheets
python main.py --industry healthcare --sync-sheets
```

### LinkedIn export → ICP (optional)

```bash
python scripts/convert_linkedin_export.py path/to/export.csv --out data/linkedin_from_scraper.csv
python main.py --sources linkedin --linkedin-csv data/linkedin_from_scraper.csv --no-sync-sheets
```

---

## Outputs & checkpoints

| File | When |
|---|---|
| `output/checkpoint_hits.*` | After each search query |
| `output/checkpoint_leads.jsonl` | After each enriched company |
| `output/checkpoint_progress.json` | Status / counts |
| `output/icp_leads_pending_verification.csv` / `.xlsx` / `.json` | Verification queue |

If the run crashes or you Ctrl+C, checkpoints already on disk are kept.

---

## Verification workflow (team)

1. Open the export (XLSX/CSV) or shared Google Sheet.
2. Confirm company, website, industry, location, decision-maker.
3. Confirm employee count / mid-market fit.
4. Answer review columns (`review_*`) and set `keep_in_icp` to `yes` or `no`.
5. Fill `verified_by` / `verified_at`.

Automated `qa_flags` highlight problems (missing URL, redirects, generic text, gov/dummy sites, name/location mismatch, future/stale dates, unsupported claims). See [RULES_BOOK.md](docs/RULES_BOOK.md).

---

## Optional: Google Sheets sync

Default in a fresh clone: set `google_sheets.enabled: false` in `config.yaml` until credentials exist (recommended for local testing with `--no-sync-sheets`).

1. Enable **Google Sheets API** + **Google Drive API** in Google Cloud.
2. Create a service account → download JSON → save as `secrets/google_service_account.json`.
3. Share your spreadsheet with the service account email as **Editor**.
4. Set in `config.yaml`:

```yaml
google_sheets:
  enabled: true
  spreadsheet_id: "YOUR_SHEET_ID"
  credentials_json: secrets/google_service_account.json
  mode: merge
```

5. Sync:

```bash
python scripts/sync_to_google_sheets.py
# or after a crawl without --no-sync-sheets
```

`merge` mode keeps team columns: `keep_in_icp`, `verified_by`, `verified_at`, `notes`, and `review_*`.

**Tabs:** by default sync writes **one sheet tab per industry** plus a combined overview:

| Tab | Contents |
|---|---|
| Healthcare | Healthcare leads |
| Logistics | Logistics & transportation |
| Manufacturing | Manufacturing |
| Professional Services | Professional services |
| Education | Education |
| All ICP Leads | Combined unique set |
| Sync Status | Last sync time + per-tab counts |

Turn off the combined tab with `write_combined_tab: false`, or use a single tab with `split_by_industry: false`.

---

## Configuration

Edit `config.yaml` for:

- Geo phase / industries / keywords  
- Source enablement (jobs, news, bids, tech, new_biz)  
- Blocklist & noise patterns  
- QA flags & scoring weights  
- Delays (60s between searches by default)

Copy `.env.example` → `.env` only if you use LinkedIn live mode or env overrides for Sheets.

---

## Important limits

- Public search rarely exposes exact headcount — **humans verify size**.
- Be polite: ~1.2s between page fetches; **60s** between search queries.
- LinkedIn **live** automation can violate LinkedIn ToS — prefer CSV import.
- Discovery quality varies; re-run periodically and prefer seed lists for known accounts.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `No hits found` | Try `--dry-run` with one industry; check network; widen `--sources` |
| Sheet sync errors | Use `--no-sync-sheets` or add `secrets/google_service_account.json` |
| Excel columns broken | Use the `.xlsx` export (or CSV with UTF-8 BOM + QUOTE_ALL) |
| Too many gov/blog hits | Confirm latest `config.yaml` negatives / blocklist; see RULES_BOOK |
| Want PA/CT/MA | Run with `--geo expand` after NJ/NY is exhausted |

---

## License / use

Internal tooling for American Team LLC SDR workflows. Do not commit secrets, cookies, or live lead exports to git.
