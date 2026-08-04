#!/usr/bin/env python3
"""Generate American Team LLC SDR Pipeline team presentation (.pptx)."""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "American_Team_LLC_SDR_Pipeline_Team_Guide.pptx"

# Brand palette — navy / steel / warm accent (not purple/cream AI defaults)
NAVY = RGBColor(0x0F, 0x2A, 0x44)
STEEL = RGBColor(0x2C, 0x4A, 0x66)
ACCENT = RGBColor(0xC4, 0x5C, 0x26)
TEAL = RGBColor(0x1F, 0x6F, 0x6A)
LIGHT = RGBColor(0xF5, 0xF7, 0xF9)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0x5A, 0x6A, 0x78)
DARK = RGBColor(0x1A, 0x1F, 0x26)
GREEN = RGBColor(0x2E, 0x6B, 0x4F)
AMBER = RGBColor(0x8A, 0x5A, 0x12)


def set_run(run, text, *, size=18, bold=False, color=DARK, font="Calibri"):
    run.text = text
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    run.font.name = font


def add_bg(slide, color=LIGHT):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(7.5)
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()


def add_top_bar(slide):
    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.12)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = ACCENT
    bar.line.fill.background()


def add_footer(slide, page: int, total: int):
    box = slide.shapes.add_textbox(Inches(0.5), Inches(7.05), Inches(10), Inches(0.3))
    p = box.text_frame.paragraphs[0]
    set_run(
        __ensure_run(p),
        "American Team LLC  ·  SDR Playbook Automation  ·  Confidential",
        size=10,
        color=MUTED,
    )
    num = slide.shapes.add_textbox(Inches(11.5), Inches(7.05), Inches(1.3), Inches(0.3))
    np = num.text_frame.paragraphs[0]
    np.alignment = PP_ALIGN.RIGHT
    set_run(__ensure_run(np), f"{page} / {total}", size=10, color=MUTED)


def __ensure_run(paragraph):
    if paragraph.runs:
        return paragraph.runs[0]
    return paragraph.add_run()


def title_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(slide, NAVY)
    accent = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.18), Inches(7.5)
    )
    accent.fill.solid()
    accent.fill.fore_color.rgb = ACCENT
    accent.line.fill.background()

    box = slide.shapes.add_textbox(Inches(0.9), Inches(2.0), Inches(11), Inches(1))
    p = box.text_frame.paragraphs[0]
    set_run(__ensure_run(p), "AMERICAN TEAM LLC", size=16, bold=True, color=ACCENT)

    box2 = slide.shapes.add_textbox(Inches(0.9), Inches(2.6), Inches(11.2), Inches(2))
    tf = box2.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    set_run(__ensure_run(p), "How Our SDR Pipeline Works", size=40, bold=True, color=WHITE)
    p2 = tf.add_paragraph()
    set_run(
        __ensure_run(p2),
        "A team guide to finding private-sector IT projects —\nwho we target, how AI helps, and what humans own.",
        size=20,
        color=RGBColor(0xC8, 0xD4, 0xE0),
    )

    box3 = slide.shapes.add_textbox(Inches(0.9), Inches(5.8), Inches(11), Inches(0.8))
    p = box3.text_frame.paragraphs[0]
    set_run(
        __ensure_run(p),
        "Based on the SDR Playbook  ·  ICP Crawler live  ·  Shared verification sheet",
        size=14,
        color=RGBColor(0x9A, 0xB0, 0xC4),
    )


def section_title(slide, title: str, subtitle: str = ""):
    add_top_bar(slide)
    box = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12), Inches(0.6))
    p = box.text_frame.paragraphs[0]
    set_run(__ensure_run(p), title, size=28, bold=True, color=NAVY)
    if subtitle:
        sub = slide.shapes.add_textbox(Inches(0.6), Inches(0.95), Inches(12), Inches(0.4))
        sp = sub.text_frame.paragraphs[0]
        set_run(__ensure_run(sp), subtitle, size=14, color=MUTED)


def bullet_block(slide, left, top, width, height, items, *, size=15):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.level = 0
        p.space_after = Pt(8)
        set_run(__ensure_run(p), f"•  {item}", size=size, color=DARK)


def card(slide, left, top, width, height, title, lines, *, title_color=NAVY, accent=TEAL):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        Inches(left),
        Inches(top),
        Inches(width),
        Inches(height),
    )
    shape.adjustments[0] = 0.05
    shape.fill.solid()
    shape.fill.fore_color.rgb = WHITE
    shape.line.color.rgb = RGBColor(0xD8, 0xDE, 0xE6)

    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(0.1), Inches(height)
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = accent
    bar.line.fill.background()

    tbox = slide.shapes.add_textbox(
        Inches(left + 0.25), Inches(top + 0.15), Inches(width - 0.4), Inches(0.4)
    )
    set_run(__ensure_run(tbox.text_frame.paragraphs[0]), title, size=15, bold=True, color=title_color)

    body = slide.shapes.add_textbox(
        Inches(left + 0.25), Inches(top + 0.55), Inches(width - 0.4), Inches(height - 0.7)
    )
    tf = body.text_frame
    tf.word_wrap = True
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(4)
        set_run(__ensure_run(p), f"•  {line}", size=12, color=DARK)


def add_table(slide, left, top, width, rows, col_widths=None):
    """rows: list of list of strings; first row = header."""
    n_rows = len(rows)
    n_cols = len(rows[0])
    table_shape = slide.shapes.add_table(
        n_rows, n_cols, Inches(left), Inches(top), Inches(width), Inches(0.4 * n_rows)
    )
    table = table_shape.table
    if col_widths:
        for i, w in enumerate(col_widths):
            table.columns[i].width = Inches(w)
    for r, row in enumerate(rows):
        for c, val in enumerate(row):
            cell = table.cell(r, c)
            cell.text = ""
            p = cell.text_frame.paragraphs[0]
            run = __ensure_run(p)
            is_header = r == 0
            set_run(
                run,
                val,
                size=11 if not is_header else 11,
                bold=is_header,
                color=WHITE if is_header else DARK,
            )
            cell.fill.solid()
            cell.fill.fore_color.rgb = NAVY if is_header else (WHITE if r % 2 == 0 else LIGHT)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slides_meta = []

    def track(fn):
        slides_meta.append(fn)

    # --- 1 Title ---
    track(lambda: title_slide(prs))

    # --- 2 Agenda ---
    def s_agenda():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "What we’ll cover today", "15-minute team walkthrough")
        items = [
            "The one rule that drives everything we do",
            "Who is in our Ideal Customer Profile (ICP)",
            "The end-to-end pipeline: Identify → Engage → Handoff",
            "What AI / automation does vs what SDRs own",
            "How leads are generated (trigger signals, not cold spray)",
            "What we already built (ICP crawler + shared sheet)",
            "Weekly rhythm and 90-day plan",
            "How success is measured",
        ]
        bullet_block(slide, 0.8, 1.6, 11, 5, items, size=18)

    track(s_agenda)

    # --- 3 Core rule ---
    def s_rule():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "The core rule", "From the SDR Playbook")

        banner = slide.shapes.add_shape(
            MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.6), Inches(1.5), Inches(12.1), Inches(1.6)
        )
        banner.adjustments[0] = 0.04
        banner.fill.solid()
        banner.fill.fore_color.rgb = NAVY
        banner.line.fill.background()
        tb = slide.shapes.add_textbox(Inches(0.9), Inches(1.75), Inches(11.5), Inches(1.2))
        tf = tb.text_frame
        tf.word_wrap = True
        set_run(
            __ensure_run(tf.paragraphs[0]),
            "Do not sell technology first.",
            size=26,
            bold=True,
            color=WHITE,
        )
        p2 = tf.add_paragraph()
        set_run(
            __ensure_run(p2),
            "Find companies going through business change that creates technology demand — then start insight-led conversations.",
            size=16,
            color=RGBColor(0xC8, 0xD4, 0xE0),
        )

        card(
            slide,
            0.6,
            3.5,
            3.9,
            2.8,
            "Wrong approach",
            [
                "Cold pitch our stack",
                "Spray large lists",
                "Talk products first",
                "Ignore timing / change",
            ],
            accent=RGBColor(0x8B, 0x3A, 0x2F),
        )
        card(
            slide,
            4.7,
            3.5,
            3.9,
            2.8,
            "Right approach",
            [
                "Spot a real business trigger",
                "Match ICP + mid-market fit",
                "Hypothesis: what project likely follows",
                "Insight-led outreach",
            ],
            accent=GREEN,
        )
        card(
            slide,
            8.8,
            3.5,
            3.9,
            2.8,
            "Why it works",
            [
                "Budget follows change",
                "Hiring = active spend signal",
                "New CIO = open window",
                "Quality > volume",
            ],
            accent=TEAL,
        )

    track(s_rule)

    # --- 4 ICP ---
    def s_icp():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(
            slide,
            "Who we target (ICP)",
            "Only accounts that match geography, size, and industry",
        )
        card(
            slide,
            0.6,
            1.5,
            4.0,
            2.4,
            "Geography",
            ["New Jersey & New York first", "Northeast mid-market focus", "PA · CT · MA in scope"],
            accent=TEAL,
        )
        card(
            slide,
            4.8,
            1.5,
            4.0,
            2.4,
            "Company size",
            ["~50–1,000 employees", "Mid-market (verify manually)", "Not enterprise mega-vendors"],
            accent=ACCENT,
        )
        card(
            slide,
            9.0,
            1.5,
            3.7,
            2.4,
            "Industries",
            [
                "Healthcare · Logistics",
                "Manufacturing",
                "Professional services",
                "Education",
            ],
            accent=STEEL,
        )

        add_table(
            slide,
            0.6,
            4.2,
            12.1,
            [
                ["Industry", "Watch for these triggers", "Likely IT projects"],
                [
                    "Healthcare",
                    "Clinic acquisition, portal complaints, EHR/IT hiring",
                    "Workflow, BI, portals, cyber, integration",
                ],
                [
                    "Logistics",
                    "New warehouse, fleet growth, dispatch hiring",
                    "Fleet systems, mobile, tracking, integrations",
                ],
                [
                    "Manufacturing",
                    "ERP hiring, new lines, warehouse modernization",
                    "ERP, inventory, shop-floor data, cloud",
                ],
                [
                    "Prof. services",
                    "Geo expansion, ops hiring, mergers",
                    "CRM, client portals, docs, analytics",
                ],
                [
                    "Education",
                    "New campus, enrollment growth, LMS/SIS hiring",
                    "SIS, LMS, portals, enrollment, cyber, analytics",
                ],
            ],
            col_widths=[2.2, 5.2, 4.7],
        )

    track(s_icp)

    # --- 5 Pipeline overview ---
    def s_pipeline():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(
            slide,
            "End-to-end pipeline",
            "Identify → Research → Engage → Qualify → Develop",
        )
        stages = [
            ("0", "Foundation", "ICP + portals"),
            ("1", "List build", "25 → 50 → 300"),
            ("2", "Signals", "Jobs, news, bids"),
            ("3", "Research", "Account briefs"),
            ("4", "Map buyers", "Stakeholders"),
            ("5", "Outreach", "AI draft / human send"),
            ("6", "Discovery", "Human calls"),
            ("7", "Qualify", "Fit & timing"),
            ("8", "Handoff", "Warm package"),
        ]
        x0 = 0.45
        w = 1.3
        for i, (num, name, sub) in enumerate(stages):
            left = x0 + i * 1.4
            shape = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(1.7), Inches(w), Inches(1.7)
            )
            shape.adjustments[0] = 0.08
            shape.fill.solid()
            shape.fill.fore_color.rgb = WHITE
            shape.line.color.rgb = RGBColor(0xD0, 0xD7, 0xE0)
            nbox = slide.shapes.add_textbox(Inches(left), Inches(1.85), Inches(w), Inches(0.35))
            np = nbox.text_frame.paragraphs[0]
            np.alignment = PP_ALIGN.CENTER
            set_run(__ensure_run(np), num, size=18, bold=True, color=ACCENT)
            tbox = slide.shapes.add_textbox(Inches(left + 0.05), Inches(2.25), Inches(w - 0.1), Inches(0.9))
            tf = tbox.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            set_run(__ensure_run(p), name, size=12, bold=True, color=NAVY)
            p2 = tf.add_paragraph()
            p2.alignment = PP_ALIGN.CENTER
            set_run(__ensure_run(p2), sub, size=10, color=MUTED)

        add_table(
            slide,
            0.6,
            3.8,
            12.1,
            [
                ["Stage", "Automate?", "Owner", "Output"],
                ["1. List build", "High", "AI + SDR review", "Scored account list"],
                ["2. Signal monitor", "Very high", "AI agents + alerts", "Daily scored signal feed"],
                ["5. Outreach", "Medium", "AI draft + human send", "Trigger-tied sequences"],
                ["6. Discovery", "Low", "SDR (human)", "Call notes + pain points"],
                ["8. Handoff", "High", "AI summary + CRM", "Brief, map, next steps"],
            ],
            col_widths=[3.0, 2.2, 3.2, 3.7],
        )

    track(s_pipeline)

    # --- 6 AI vs Human ---
    def s_ai_human():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "AI vs human ownership", "Automation amplifies SDRs — it does not replace judgment")
        card(
            slide,
            0.6,
            1.5,
            6.0,
            5.0,
            "Fully automatable",
            [
                "Job monitors (CIO, cloud, ERP, cyber, data)",
                "News / press / funding / M&A ingest",
                "Tech-stack scans (legacy CMS / ERP clues)",
                "Bid alerts: BidNet, DemandStar, SAM.gov",
                "Signal scoring + Slack/email digests",
                "Account briefs & outreach drafts",
                "Handoff summary packs",
                "ICP list discovery (our crawler)",
            ],
            accent=TEAL,
        )
        card(
            slide,
            6.9,
            1.5,
            5.8,
            5.0,
            "Keep human (or human-approved)",
            [
                "Final ICP priority / first 25 picks",
                "Sending outreach (brand + compliance)",
                "Discovery calls & qualification calls",
                "Multi-threading / relationship strategy",
                "Vendor portal registration quality",
                "Conference & association relationships",
                "keep_in_icp verification on the sheet",
                "Employee-count confirmation",
            ],
            accent=ACCENT,
        )

    track(s_ai_human)

    # --- 7 Lead generation ---
    def s_leads():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(
            slide,
            "Where AI generates leads",
            "Only ICP + a real trigger — never cold list spray",
        )
        add_table(
            slide,
            0.5,
            1.45,
            12.3,
            [
                ["AI use case", "What it watches", "Lead you get", "Pri"],
                ["ICP list builder", "NE mid-market · 5 industries", "Ranked seed accounts", "P0"],
                ["Hiring-signal agent", "IT / cloud / ERP / cyber roles", "Company + “hiring = budget”", "P0"],
                ["News / funding agent", "Expansion, M&A, PE, new facility", "Change event + timing", "P0"],
                ["Leadership-change", "New CIO / CTO / COO / CDO", "New leader + outreach window", "P0"],
                ["Tech-debt scanner", "Legacy CMS / weak portals", "Modernization angle + proof", "P1"],
                ["RFP / vendor watcher", "BidNet · DemandStar · SAM.gov", "Formal opportunity + keywords", "P1"],
                ["Brief + outreach writer", "Signals + industry project map", "1-pager + draft (human sends)", "P0"],
            ],
            col_widths=[3.0, 3.6, 4.5, 1.2],
        )

    track(s_leads)

    # --- 8 Architecture ---
    def s_arch():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "System architecture (simple view)", "Ingest → Intelligence → Act")
        card(
            slide,
            0.5,
            1.5,
            4.0,
            4.2,
            "1. Data layer (ingest)",
            [
                "Apollo / ZoomInfo / Sales Nav",
                "Crunchbase (funding / M&A)",
                "Job boards + career pages",
                "NJBIZ / ROI-NJ / alerts",
                "BuiltWith / Wappalyzer",
                "BidNet / DemandStar / SAM",
                "ICP crawler (web, jobs, news…)",
            ],
            accent=STEEL,
        )
        card(
            slide,
            4.7,
            1.5,
            4.0,
            4.2,
            "2. Intelligence (AI brain)",
            [
                "Normalize → 6 trigger types",
                "ICP fit + recency + impact",
                "Project hypothesis by industry",
                "Stakeholder enrichment",
                "Brief + message drafts",
                "Daily digest to SDR",
            ],
            accent=ACCENT,
        )
        card(
            slide,
            8.9,
            1.5,
            3.9,
            4.2,
            "3. Execution (act)",
            [
                "HubSpot / Salesforce CRM",
                "Plans on first 25 accounts",
                "Sequence tools",
                "Manual LinkedIn + calls",
                "Qualification fields",
                "Handoff to solutions",
            ],
            accent=GREEN,
        )

        note = slide.shapes.add_textbox(Inches(0.6), Inches(5.9), Inches(12), Inches(0.7))
        tf = note.text_frame
        tf.word_wrap = True
        set_run(
            __ensure_run(tf.paragraphs[0]),
            "Score v1 = ICP fit (0–40) + Trigger strength (0–30) + Recency (0–15) + Access to buyer (0–15).  "
            "Act on ≥70 · Research queue 50–69 · Archive <50.  Hiring for IT + new CIO = highest trigger strength.",
            size=13,
            color=MUTED,
        )

    track(s_arch)

    # --- 9 What we built ---
    def s_built():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(
            slide,
            "What we already built",
            "ICP Lead Crawler — Stage 1 (List build) is live",
        )
        card(
            slide,
            0.5,
            1.5,
            6.2,
            3.3,
            "ICP crawler does",
            [
                "Discovers companies from web, jobs, news, bids, tech, LinkedIn, seeds",
                "Dedupes to one row per company",
                "Enriches website + contacts + hints",
                "Scores ICP fit and exports a verification queue",
                "Checkpoints after every search / enrich",
            ],
            accent=TEAL,
        )
        card(
            slide,
            6.95,
            1.5,
            5.8,
            3.3,
            "Team review (one sheet)",
            [
                "Shared Google Sheet = master queue",
                "Set keep_in_icp = yes / no",
                "Fill verified_by + verified_at",
                "Confirm size before outreach",
                "Re-sync keeps your verification columns",
            ],
            accent=ACCENT,
        )
        bullet_block(
            slide,
            0.7,
            5.0,
            12,
            1.6,
            [
                "Sources: web · jobs · news · bids · tech · LinkedIn CSV · seeds",
                "Output: pending verification list — not a finished CRM dump",
                "Next upgrades: Apollo size, BuiltWith, HubSpot import of approved rows",
            ],
            size=15,
        )

    track(s_built)

    # --- 10 How team uses it ---
    def s_howto():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "How the team uses the process", "Practical workflow from discovery → conversation")
        steps = [
            ("1", "Discover", "Run crawler / import LinkedIn export → unique companies scored"),
            ("2", "Verify", "Open shared sheet → confirm website, industry, size, decision-maker"),
            ("3", "Keep / drop", "Set keep_in_icp yes/no — only “yes” enters active ICP"),
            ("4", "Watch signals", "Jobs, news, leadership, bids on the kept accounts"),
            ("5", "Brief + outreach", "AI drafts insight tied to trigger; SDR edits and sends"),
            ("6", "Converse", "Discovery call → qualify → handoff pack to solutions"),
        ]
        for i, (num, title, desc) in enumerate(steps):
            row = i // 3
            col = i % 3
            left = 0.5 + col * 4.2
            top = 1.5 + row * 2.5
            shape = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(4.0), Inches(2.2)
            )
            shape.adjustments[0] = 0.06
            shape.fill.solid()
            shape.fill.fore_color.rgb = WHITE
            shape.line.color.rgb = RGBColor(0xD0, 0xD7, 0xE0)
            n = slide.shapes.add_textbox(Inches(left + 0.2), Inches(top + 0.25), Inches(0.5), Inches(0.4))
            set_run(__ensure_run(n.text_frame.paragraphs[0]), num, size=22, bold=True, color=ACCENT)
            t = slide.shapes.add_textbox(Inches(left + 0.7), Inches(top + 0.3), Inches(3.0), Inches(0.4))
            set_run(__ensure_run(t.text_frame.paragraphs[0]), title, size=16, bold=True, color=NAVY)
            d = slide.shapes.add_textbox(Inches(left + 0.25), Inches(top + 0.85), Inches(3.5), Inches(1.1))
            dtf = d.text_frame
            dtf.word_wrap = True
            set_run(__ensure_run(dtf.paragraphs[0]), desc, size=13, color=DARK)

    track(s_howto)

    # --- 11 Weekly rhythm ---
    def s_week():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "Weekly operating rhythm", "Humans focus; AI prepares overnight")
        add_table(
            slide,
            0.6,
            1.5,
            12.1,
            [
                ["Day", "Human focus", "AI / automation overnight"],
                ["Mon", "Review signal digest, update target list", "News, jobs, funding, leadership crawl + scores"],
                ["Tue", "Deep research top accounts, finalize plans", "Account briefs, stakeholders, tech scan"],
                ["Wed", "Approve & send outreach / LinkedIn", "Personalized drafts tied to each trigger"],
                ["Thu", "Discovery calls, qualify, CRM hygiene", "Call note summary, qualification assist"],
                ["Fri", "Pipeline review, messaging learnings", "Opp scoring, next-week list, attribution"],
            ],
            col_widths=[1.3, 5.0, 5.8],
        )

    track(s_week)

    # --- 12 90-day ---
    def s_90():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "90-day build plan", "Foundation → Automate signals → Scale quality")
        card(
            slide,
            0.5,
            1.5,
            4.0,
            4.5,
            "Days 1–30 · Foundation",
            [
                "Lock ICP fields in CRM",
                "Pick first 25 (5 per industry)",
                "Register vendor portals",
                "Google Alerts + job RSS",
                "Manual process + AI briefs",
                "Verify crawler sheet weekly",
            ],
            accent=STEEL,
        )
        card(
            slide,
            4.7,
            1.5,
            4.0,
            4.5,
            "Days 31–60 · Automate",
            [
                "Hiring + news + funding agents",
                "Scoring + Slack digest",
                "Expand to 50 accounts",
                "Outreach draft pipeline",
                "Measure replies & meetings",
            ],
            accent=ACCENT,
        )
        card(
            slide,
            8.9,
            1.5,
            3.9,
            4.5,
            "Days 61–90 · Scale",
            [
                "Tech-stack + RFP watchers",
                "Handoff pack automation",
                "Grow toward 100–300 ICP",
                "Attribution: which signals win",
                "Target: 3–5 conversations / month",
            ],
            accent=GREEN,
        )

    track(s_90)

    # --- 13 Success ---
    def s_success():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide)
        section_title(slide, "How we measure success", "Quality over volume — from the playbook")

        metrics = [
            ("3–5", "Meaningful conversations\nper month"),
            ("1–2", "Strong opportunities\nper quarter"),
            ("100%", "Outreach tied to a\ndocumented trigger"),
            ("25→50", "Start accounts, then\nexpand carefully"),
        ]
        for i, (val, label) in enumerate(metrics):
            left = 0.6 + i * 3.15
            shape = slide.shapes.add_shape(
                MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(1.7), Inches(3.0), Inches(2.4)
            )
            shape.adjustments[0] = 0.08
            shape.fill.solid()
            shape.fill.fore_color.rgb = WHITE
            shape.line.color.rgb = RGBColor(0xD0, 0xD7, 0xE0)
            v = slide.shapes.add_textbox(Inches(left), Inches(2.0), Inches(3.0), Inches(0.7))
            vp = v.text_frame.paragraphs[0]
            vp.alignment = PP_ALIGN.CENTER
            set_run(__ensure_run(vp), val, size=32, bold=True, color=ACCENT)
            l = slide.shapes.add_textbox(Inches(left + 0.15), Inches(2.8), Inches(2.7), Inches(1.0))
            lp = l.text_frame
            lp.word_wrap = True
            p = lp.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            set_run(__ensure_run(p), label, size=13, color=DARK)

        extras = slide.shapes.add_textbox(Inches(0.6), Inches(4.5), Inches(12.1), Inches(2.0))
        tf = extras.text_frame
        tf.word_wrap = True
        set_run(__ensure_run(tf.paragraphs[0]), "Also operationalize these (often under-specified in playbooks):", size=14, bold=True, color=NAVY)
        for line in [
            "CRM fields for trigger type, score, hypothesis, next action",
            "Deduping & account ownership · DNC / exclusion list · compliance",
            "Enrichment QA before send · nurture vs disqualify rules · Friday win/loss attribution",
        ]:
            p = tf.add_paragraph()
            set_run(__ensure_run(p), f"•  {line}", size=14, color=DARK)

    track(s_success)

    # --- 14 Closing ---
    def s_close():
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        add_bg(slide, NAVY)
        accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.18), Inches(7.5)
        )
        accent.fill.solid()
        accent.fill.fore_color.rgb = ACCENT
        accent.line.fill.background()

        box = slide.shapes.add_textbox(Inches(0.9), Inches(1.8), Inches(11.5), Inches(1.2))
        set_run(__ensure_run(box.text_frame.paragraphs[0]), "Remember", size=18, bold=True, color=ACCENT)
        box2 = slide.shapes.add_textbox(Inches(0.9), Inches(2.4), Inches(11.5), Inches(2.2))
        tf = box2.text_frame
        tf.word_wrap = True
        set_run(
            __ensure_run(tf.paragraphs[0]),
            "Find the change. Confirm the fit. Start the conversation.",
            size=28,
            bold=True,
            color=WHITE,
        )
        p2 = tf.add_paragraph()
        p2.space_before = Pt(16)
        set_run(
            __ensure_run(p2),
            "AI discovers and drafts. SDRs verify, send, and qualify.\nOne shared sheet keeps the team aligned.",
            size=18,
            color=RGBColor(0xC8, 0xD4, 0xE0),
        )
        box3 = slide.shapes.add_textbox(Inches(0.9), Inches(5.5), Inches(11.5), Inches(1))
        set_run(
            __ensure_run(box3.text_frame.paragraphs[0]),
            "Questions? Open the ICP verification sheet and walk a live example together.",
            size=14,
            color=RGBColor(0x9A, 0xB0, 0xC4),
        )

    track(s_close)

    # Build all (title has no footer)
    total = len(slides_meta)
    for i, fn in enumerate(slides_meta):
        before = len(prs.slides)
        fn()
        # Add footer to content slides (skip title = index 0 and closing = last)
        if 0 < i < total - 1:
            slide = prs.slides[before]
            add_footer(slide, i + 1, total)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"Wrote {OUT}")
    return OUT


if __name__ == "__main__":
    build()
