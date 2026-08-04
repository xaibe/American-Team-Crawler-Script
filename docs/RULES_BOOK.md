# American Team LLC — ICP & SDR Rules Book

**Purpose:** Single source of truth for how the team finds, validates, and works private-sector IT project leads.  
**Applies to:** ICP Lead Crawler, shared verification sheet, and SDR daily workflow.  
**Source playbook:** SDR Playbook for Finding Private-Sector IT Projects.  
**Last updated:** 2026-08-04

---

## 1. Core operating rule

> **Do not sell technology first.**  
> Find companies going through **business change** that creates technology demand — then start **insight-led** conversations.

| Do | Don’t |
|---|---|
| Tie outreach to a documented trigger | Cold-spray product pitches |
| Prefer quality conversations | Chase volume for its own sake |
| Verify fit before outreach | Assume search results are accurate |
| AI discovers & drafts; humans send & qualify | Let automation send unreviewed messages |

**Success targets (playbook):**
- 3–5 meaningful conversations per month
- 1–2 strong opportunities per quarter
- Every outreach tied to a documented trigger event

---

## 2. Ideal Customer Profile (ICP)

### 2.1 Sector

| Rule | Detail |
|---|---|
| **Private sector only** | No government agencies as target accounts |
| Exclude | `.gov`, `.mil`, municipal / township / borough / “State of…” pages |
| Exclude | Blogs, personal sites, dummy / parked / “coming soon” pages |
| Exclude | Directories, listicles, job boards, social networks as “company” rows |
| `.edu` | Blocked as company websites (public universities). Private schools / education **companies** on `.com` / `.org` are in scope |

### 2.2 Geography (phased)

| Phase | States | When to use |
|---|---|---|
| **Primary** (default) | **New Jersey, New York** | Always start here |
| **Expand** | + Pennsylvania, Connecticut, Massachusetts | Only after NJ/NY is exhausted |

**CLI:** `--geo primary` · `--geo expand`

**Rule:** Do not search expand states in the same pass as primary until the team agrees NJ/NY coverage is saturated.

### 2.3 Company size

| Field | Rule |
|---|---|
| Target | Mid-market **~50–1,000 employees** |
| Automation | Soft score via on-site hints only |
| Human required | Confirm headcount (Apollo, ZoomInfo, Sales Nav, LinkedIn) before active outreach |

### 2.4 Industries (in scope)

| Key | Label | Example watch triggers | Likely project hypotheses |
|---|---|---|---|
| `healthcare` | Healthcare | Clinic acquisition, portal complaints, EHR/IT hiring | Workflow, BI, portals, EHR integration, cyber |
| `logistics` | Logistics & Transportation | New warehouse, fleet growth, dispatch hiring | Fleet, mobile, tracking, integrations |
| `manufacturing` | Manufacturing | ERP hiring, new lines, warehouse modernization | ERP, inventory, shop-floor data, cloud |
| `professional_services` | Professional Services | Geo expansion, ops hiring, mergers | CRM, client portals, docs, analytics |
| `education` | Education | New campus, enrollment growth, LMS/SIS hiring | SIS, LMS, parent/student portals, enrollment, cyber |

---

## 3. What we look for (trigger signals)

Automation and SDRs prioritize accounts with **real change**, not cold lists.

| Signal type | Why it matters | Priority |
|---|---|---|
| IT / cloud / ERP / cyber **hiring** | Hiring ≈ active budget | P0 |
| News: expansion, M&A, PE, new facility | Change creates project demand | P0 |
| New CIO / CTO / transformation leader | Open outreach window | P0 |
| **New registrations 2025–2026** | New entities often need systems | P0 |
| Legacy tech / weak portals | Modernization angle | P1 |
| RFP / bid notices (BidNet, DemandStar, SAM) | Formal opportunity | P1 |
| Pain signals (downtime, portal complaints) | Operational need | P1 |

**Rule:** A lead without a credible trigger stays in research / nurture — it is not ready for insight-led outreach.

---

## 4. Discovery sources (crawler)

| Source flag | What it finds | Notes |
|---|---|---|
| `web` | Company websites by industry + location | Private-sector filters applied |
| `jobs` | Hiring for CIO / IT / cloud / ERP / cyber roles | Prefer career pages over job boards |
| `news` | Expansion, funding, M&A, press | Local press preferred (e.g. NJBIZ, ROI-NJ) |
| `bids` | BidNet / DemandStar / SAM.gov IT opportunities | Portal domains allowed for this source |
| `tech` | Legacy CMS / portal / ERP modernization clues | |
| `new_biz` | Formed / registered / launched **2025–2026** | Open-web signals; SOS DBs often paywalled |
| `linkedin` | Sales Nav / scraper CSV or live DM search | CSV preferred; live = ToS risk |
| `seeds` | Manual `data/seed_accounts.csv` | Highest-trust starting list |

**Rate limit:** Wait **60 seconds** between web / LinkedIn search queries (do not lower casually).

---

## 5. Exclusion & noise rules (must not become leads)

### 5.1 Never treat as the company website

Social, directories, data vendors, news wires used as “the company,” free hosts, parking pages, major consumer platforms — see `config.yaml` → `blocklist_domains`.

### 5.2 Search negatives (always applied)

Exclude from discovery queries where possible:
- directories / “list of” / “top N”
- job-board spam in web discovery
- LinkedIn / Yelp / ZoomInfo as primary company hit
- government / blog / blogspot
- dummy / coming soon / under construction / domain for sale
- Wikipedia / Reddit / Quora

### 5.3 Title / snippet noise patterns

Reject hits matching patterns such as: list of, top/best N, companies in, email finder, lead gen, directory, yellow pages, parked domain, lorem ipsum, etc. (`noise_title_patterns` in config).

---

## 6. Deduplication rules

| Rule | Detail |
|---|---|
| One row per company | Dedupe by **domain**, else normalized **company name** |
| Across sources | Web + jobs + news + bids + tech + LinkedIn + new_biz merge into one account |
| Conflicts | Keep the stronger row; merge decision-maker fields when useful |
| Re-sync to Google Sheet | Upsert by domain/name; **preserve** team columns: `keep_in_icp`, `verified_by`, `verified_at`, `notes`, `review_*`. One **tab per industry** (+ optional All ICP Leads) |

---

## 7. Enrichment rules

When a candidate website is accepted:

1. Fetch homepage (follow redirects; record status).
2. Optionally follow `/about` (and similar) for mid-market / founding signals.
3. Extract: description, emails, phones, mid-market hints, tech hints.
4. Attach industry **likely projects** from config.
5. Run **automated QA** (Section 8).
6. Score ICP fit (Section 9).

**Politeness:** Default ~1.2s delay between page fetches. Do not hammer sites.

---

## 8. Accuracy & validity rules (automated QA)

These checks run on every enriched lead. Flags appear in `qa_flags`. Severe flags set `status = needs_qa` and reduce score.

### 8.1 Automated checks

| Check | Flag code | Severity |
|---|---|---|
| Missing source URL | `missing_source_url` | Medium |
| Missing company website | `missing_website` | Medium |
| Page HTTP error (≥400) | `page_http_error` | **Severe** |
| Redirect occurred | `page_redirected` | Low |
| Final domain ≠ start domain | `redirect_domain_mismatch` | Medium |
| Empty or generic description | `empty_or_generic_description` | Medium |
| Parked / dummy / for-sale content | `parked_or_dummy_site` | **Severe** |
| Blog / free-host / shortener domain | `suspicious_domain` | **Severe** |
| `.gov` / government domain | `government_domain` | **Severe** |
| Government-style page language | `possible_government_content` | Low |
| Company name ≠ page title / domain | `company_name_mismatch` | High |
| Location contradicts ICP geo | `location_mismatch` | High |
| Location not confirmed on page | `location_unconfirmed` | Low |
| Publication year in the future | `future_publication_date` | High |
| Invalid registration year | `invalid_registration_year` | High |
| Very old copyright (stale index?) | `possibly_stale_page` | Medium |
| Trigger claim not backed by page text | `claim_without_supporting_text` | Medium |
| Duplicate company/domain | *(removed in dedupe)* | — |

**Config:** `quality.drop_severe` (default `false`) — if `true`, severe-flagged rows are dropped from export entirely.

### 8.2 Human review checklist (required before outreach)

Fill on the shared sheet (`yes` / `no` / note):

| # | Question | Column |
|---|---|---|
| 1 | Does this information relate to the **target company**? | `review_relates_to_company` |
| 2 | Is the **location** correct (NJ/NY first)? | `review_location_correct` |
| 3 | Is the information **recent enough** to be actionable? | `review_recent_enough` |
| 4 | Does it indicate a **genuine project or business change**? | `review_genuine_change` |
| 5 | Is the page **current**, or an old page still indexed by Google? | `review_page_current` |

### 8.3 Final keep / drop

| Field | Values | Meaning |
|---|---|---|
| `keep_in_icp` | `yes` / `no` | Only `yes` enters the active ICP / outreach list |
| `verified_by` | Name | Who reviewed |
| `verified_at` | Date | When reviewed |

**Rule:** No outreach until `keep_in_icp = yes` and checklist questions are answered.

---

## 9. Scoring rules (v1 crawler)

Approximate fit score (higher = better candidate for review):

| Component | Typical weight | Notes |
|---|---|---|
| Location match | 0–30 | Active geo phase (NJ/NY primary) |
| Industry match | 0–30 | Tagged industry + keyword evidence |
| Real company site | 0–20 | Substantial page description |
| Mid-market hints | 0–10 | Employees / HQ / multi-site language |
| Contact present | 0–10 | Email or phone on site |
| Source signal | 0–10 | Bids/jobs/news/new_biz score higher than cold web |
| New registration 2025+ | +12 | When year detected on page |
| LinkedIn DM present | +5 | Decision-maker signal |
| QA penalty | −0 to −50 | Sum of flag penalties |

**Export floor:** Default `min_score_to_export` ≈ 40 (configurable).  
**Playbook signal score (future CRM):** Act ≥70 · Research 50–69 · Archive &lt;50 (ICP fit + trigger + recency + buyer access).

---

## 10. Pipeline stages (end-to-end)

| Stage | Playbook step | Automate? | Owner | Output |
|---|---|---|---|---|
| 0 | Foundation (ICP + vendor portals) | Partial | Leadership + ops | ICP definition; Ariba/Coupa/ISN live |
| 1 | List build (25 → 50 → 100–300) | High | AI + SDR review | Scored verification queue |
| 2 | Monitor trigger events | Very high | AI + alerts | Daily scored signal feed |
| 3 | Research deeply | High | AI brief + SDR edit | Account brief |
| 4 | Map stakeholders | Medium | Enrichment + SDR | Buying committee |
| 5 | Personalized outreach | Medium | AI draft + **human send** | Trigger-tied sequences |
| 6 | Discovery conversations | Low | SDR human | Call notes |
| 7 | Qualify (budget / timing / fit) | Medium | AI assist + SDR | Opp or nurture |
| 8 | Handoff to solutions | High | AI summary + CRM | Warm package |

### Human must own

- Final ICP priority / first 25 picks  
- Sending outreach (brand + compliance)  
- Discovery calls and qualification judgment  
- Multi-threading / relationship strategy  
- Vendor portal registration quality  
- `keep_in_icp` decisions on the sheet  

### Automation may own

- Discovery crawls, dedupe, enrichment, QA flags, scoring  
- Signal digests, draft briefs, draft outreach  
- Sheet sync of unique leads  

---

## 11. Weekly operating rhythm

| Day | Human focus | Automation overnight |
|---|---|---|
| Mon | Review signal digest; update target list | News, jobs, funding, leadership, new_biz crawl |
| Tue | Deep research top accounts | Briefs, stakeholders, tech scan |
| Wed | Approve & send outreach / LinkedIn | Personalized drafts tied to triggers |
| Thu | Discovery calls; qualify; CRM hygiene | Call summaries; qualification assist |
| Fri | Pipeline review; messaging learnings | Opp scoring; next-week list; attribution |

---

## 12. New company registrations (2025–2026)

| Rule | Detail |
|---|---|
| In scope | Private companies formed / incorporated / registered / launched in **2025 or 2026** |
| Geography | Same phase rules (NJ/NY first) |
| Source | Crawler flag `new_biz` |
| Evidence | Prefer on-page founding / formation language; store `registration_year` when found |
| Limitation | Official Secretary of State databases are often paywalled — treat open-web hits as **candidates**, then verify |

---

## 13. Compliance & platform rules

| Rule | Detail |
|---|---|
| CAN-SPAM / email law | Follow legal requirements; honor opt-outs |
| LinkedIn | Prefer Sales Nav CSV; live crawl can violate ToS — use owned accounts only, low volume |
| PII | Store only what is needed for outreach; no FastPeopleSearch / personal skip-trace in this ICP pipeline |
| Brand | AI may draft; **humans approve and send** |
| DNC / exclusions | Maintain do-not-contact: customers, competitors, bad fits, prior opt-outs |

---

## 14. Shared team sheet rules

| Rule | Detail |
|---|---|
| One workbook | Shared Google Spreadsheet is the team review surface |
| Tabs by industry | Healthcare · Logistics · Manufacturing · Professional Services · Education |
| Combined tab | Optional `All ICP Leads` overview (`write_combined_tab`) |
| Sync Status | Last sync time + row counts per tab |
| Sync mode | **Merge** (default): update company data; keep verification / review columns |
| Do not use | `replace` mode unless intentionally wiping human work |
| Local files | CSV / XLSX remain backups; sheet is for collaboration |

Sheet: [ICP Leads Pending Verification](https://docs.google.com/spreadsheets/d/1_tSxjhUXxKCgkn2JBceGNXMh_CyRy6KOfmVNRSPjprI/edit?usp=sharing)

---

## 15. Decision tree (quick)

```
New hit found?
  ├─ Government / blog / parked / directory? → DROP
  ├─ Outside active geo phase? → DROP or hold for expand phase
  ├─ Duplicate of existing company? → MERGE / skip
  ├─ Enrich + QA
  │     ├─ Severe QA flags? → needs_qa (or drop if drop_severe)
  │     └─ Score < min? → do not export
  └─ Human review checklist
        ├─ Any “no” on location / company / genuineness? → keep_in_icp = no
        ├─ Stale or not actionable? → nurture / archive
        └─ All clear + trigger documented? → keep_in_icp = yes → outreach
```

---

## 16. Config & code map

| Topic | Where it lives |
|---|---|
| ICP geo, industries, size | `config.yaml` → `icp` |
| Search negatives | `config.yaml` → `search.negative_keywords` |
| QA + review questions | `config.yaml` → `quality` |
| Blocklist / noise patterns | `config.yaml` → `blocklist_domains`, `noise_title_patterns` |
| Sources (jobs/news/bids/tech/new_biz) | `config.yaml` → `sources` |
| Geo helpers | `src/geo.py` |
| QA engine | `src/quality.py` |
| Scoring | `src/scoring.py` |
| New biz discovery | `src/sources/new_biz_discovery.py` |
| CLI | `main.py` (`--geo`, `--sources`, `--industry`) |

---

## 17. Change control

When rules change:

1. Update **this Rules Book** first.  
2. Mirror the change in `config.yaml` (and code if needed).  
3. Tell the team (sheet note or short Slack/email).  
4. Re-run discovery only after the team understands the new filter.

---

*American Team LLC — Confidential. For internal SDR / ops use.*
