"""Build docs/report/Carry-Writeup.pdf (3-4 page project write-up).

Usage:
    FONT_DIR=/path/to/fonts python docs/report/build_writeup.py

Requirements (install in a virtual environment outside the repo):
    pip install reportlab

Fonts (not committed). Put these files in FONT_DIR (default: docs/report/fonts):
    Poppins-Regular.ttf, Poppins-Medium.ttf, Poppins-SemiBold.ttf, Poppins-Bold.ttf
        from https://github.com/google/fonts/tree/main/ofl/poppins
    JetBrainsMono-Regular.ttf, JetBrainsMono-Bold.ttf
        from https://github.com/JetBrains/JetBrainsMono/releases (fonts/ttf/)
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from functools import partial

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen.canvas import Canvas
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    CondPageBreak,
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

HERE = Path(__file__).resolve().parent
FONT_DIR = Path(os.environ.get("FONT_DIR", HERE / "fonts"))
OUT = HERE / "Carry-Writeup.pdf"

TITLE = "Carry"
SUBTITLE = "Automated market-commentary intelligence for retail investors"
META = "Akshat Sipany · Personal project, 2026 · Project write-up"
LIVE_URL = "https://carry-fin.vercel.app"

BLACK = colors.black
GREY = colors.HexColor("#595959")
LIGHT = colors.HexColor("#EDEDED")
RULE = colors.HexColor("#BFBFBF")

PAGE_W, PAGE_H = A4
MARGIN_X = 20 * mm
MARGIN_TOP = 18 * mm
MARGIN_BOTTOM = 20 * mm
CONTENT_W = PAGE_W - 2 * MARGIN_X

# ── Fonts ────────────────────────────────────────────────────────────────
for name, file in [
    ("Poppins", "Poppins-Regular.ttf"),
    ("Poppins-Medium", "Poppins-Medium.ttf"),
    ("Poppins-SemiBold", "Poppins-SemiBold.ttf"),
    ("Poppins-Bold", "Poppins-Bold.ttf"),
    ("Mono", "JetBrainsMono-Regular.ttf"),
    ("Mono-Bold", "JetBrainsMono-Bold.ttf"),
]:
    path = FONT_DIR / file
    if not path.exists():
        raise SystemExit(f"Missing font {path}. See the module docstring.")
    pdfmetrics.registerFont(TTFont(name, str(path)))

pdfmetrics.registerFontFamily(
    "Poppins", normal="Poppins", bold="Poppins-Bold", italic="Poppins", boldItalic="Poppins-Bold"
)
pdfmetrics.registerFontFamily(
    "Mono", normal="Mono", bold="Mono-Bold", italic="Mono", boldItalic="Mono-Bold"
)

# ── Styles ───────────────────────────────────────────────────────────────
S_TITLE = ParagraphStyle("title", fontName="Poppins-Bold", fontSize=30, leading=34)
S_SUB = ParagraphStyle(
    "sub", fontName="Poppins-Medium", fontSize=13, leading=17, textColor=GREY, spaceBefore=2
)
S_META = ParagraphStyle(
    "meta", fontName="Poppins", fontSize=8.2, leading=11, textColor=GREY, spaceBefore=3
)
S_H1 = ParagraphStyle(
    "h1", fontName="Poppins-Bold", fontSize=15, leading=19, spaceBefore=10, spaceAfter=4,
    keepWithNext=1,
)
S_H2 = ParagraphStyle(
    "h2", fontName="Poppins-Bold", fontSize=11, leading=14, spaceBefore=6, spaceAfter=2,
    keepWithNext=1,
)
S_BODY = ParagraphStyle(
    "body", fontName="Poppins", fontSize=9.4, leading=14, alignment=TA_LEFT, spaceAfter=4
)
S_BULLET = ParagraphStyle(
    "bullet", parent=S_BODY, leftIndent=11, bulletIndent=1, spaceAfter=2,
    bulletFontName="Poppins", bulletFontSize=9.4
)
S_NOTE = ParagraphStyle(
    "note", fontName="Poppins", fontSize=7.6, leading=10.5, textColor=GREY, spaceBefore=2,
    spaceAfter=4,
)
S_CELL = ParagraphStyle("cell", fontName="Poppins", fontSize=8.4, leading=11)
S_CELL_B = ParagraphStyle("cellb", parent=S_CELL, fontName="Poppins-Bold")
S_HEAD = ParagraphStyle("head", parent=S_CELL, fontName="Poppins-Bold", textColor=colors.white)
S_CODE = ParagraphStyle("code", fontName="Mono", fontSize=8, leading=11.5)
S_CALLOUT = ParagraphStyle("callout", parent=S_BODY, spaceAfter=0)


def fix_glyphs(text: str) -> str:
    """Poppins has no arrow glyph: render arrows in the monospace font."""
    return re.sub(r"(→|←|↑|↓)", r'<font name="Mono">\1</font>', text)


def P(text: str, style: ParagraphStyle = S_BODY) -> Paragraph:
    return Paragraph(fix_glyphs(text), style)


def code(text: str) -> str:
    return f'<font name="Mono" size="8.4">{text}</font>'


def bullets(items: list[str]) -> list[Paragraph]:
    return [Paragraph(fix_glyphs(t.removeprefix("• ")), S_BULLET, bulletText="•") for t in items]


def H1(text: str) -> list:
    # CondPageBreak avoids a heading stranded at the foot of a page.
    return [CondPageBreak(32 * mm), P(text, S_H1)]


def table(rows: list[list[str]], widths: list[float], bold_rows: tuple[int, ...] = ()) -> Table:
    data = []
    for r, row in enumerate(rows):
        if r == 0:
            data.append([P(c, S_HEAD) for c in row])
        else:
            st = S_CELL_B if r in bold_rows else S_CELL
            data.append([P(c, st) for c in row])
    t = Table(data, colWidths=widths, repeatRows=1, splitByRow=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), BLACK),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 3.2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3.6),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, 1), (-1, -2), 0.4, RULE),
        ("BOX", (0, 0), (-1, -1), 0.9, BLACK),
    ]
    for r in range(1, len(rows)):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), LIGHT))
    t.setStyle(TableStyle(style))
    return t


def small_table(rows, widths, bold_rows=()):
    """Keep short tables whole on one page."""
    return KeepTogether([table(rows, widths, bold_rows)])


class Callout(Flowable):
    """Light-grey box with a thick black bar on the left."""

    def __init__(self, text: str, width: float):
        super().__init__()
        self.para = P(text, S_CALLOUT)
        self.width = width
        self.pad = 7
        self.bar = 3.2

    def wrap(self, aW, aH):
        _, h = self.para.wrap(self.width - 2 * self.pad - self.bar, aH)
        self.height = h + 2 * self.pad
        return self.width, self.height

    def draw(self):
        c = self.canv
        c.setFillColor(LIGHT)
        c.rect(0, 0, self.width, self.height, stroke=0, fill=1)
        c.setFillColor(BLACK)
        c.rect(0, 0, self.bar, self.height, stroke=0, fill=1)
        self.para.drawOn(c, self.bar + self.pad, self.pad)


class Rule(Flowable):
    def __init__(self, width, thickness=0.8, color=BLACK, space=4):
        super().__init__()
        self.width, self.t, self.color, self.space = width, thickness, color, space

    def wrap(self, aW, aH):
        return self.width, self.t + 2 * self.space

    def draw(self):
        self.canv.setStrokeColor(self.color)
        self.canv.setLineWidth(self.t)
        self.canv.line(0, self.space, self.width, self.space)


class ArchDiagram(Flowable):
    """Vector architecture diagram: 4 columns x 3 rows grid."""

    BOX_W = 30 * mm
    BOX_H = 14 * mm
    ROW_Y = (52 * mm, 30 * mm, 8 * mm)  # bottom edge of each row's boxes

    def __init__(self, width: float):
        super().__init__()
        self.width = width
        self.height = 70 * mm
        gap = (width - 4 * self.BOX_W) / 3
        self.col_x = [i * (self.BOX_W + gap) for i in range(4)]
        self.boxes = {
            # key: (col, row, name, tech lines, entry)
            "hub": (1, 0, "WebSub hub", ["Google, push on upload"], False),
            "web": (0, 1, "Web app", ["Next.js 16 on Vercel"], True),
            "api": (1, 1, "FastAPI API", ["Python, 4 uvicorn workers"], False),
            "pg": (2, 1, "PostgreSQL 16", ["pgvector + full-text"], False),
            "beat": (0, 2, "Celery beat", ["retries, renewals, grading"], False),
            "redis": (1, 2, "Redis 7", ["job broker"], False),
            "worker": (2, 2, "Celery worker", ["transcripts, LLM, embed"], False),
            "ext": (3, 2, "External APIs", ["OpenAI, YouTube,", "Supadata, yfinance"], False),
        }

    def wrap(self, aW, aH):
        return self.width, self.height

    def _box(self, key):
        col, row, *_ = self.boxes[key]
        x = self.col_x[col]
        y = self.ROW_Y[row]
        return x, y, self.BOX_W, self.BOX_H

    def _draw_box(self, c, key):
        col, row, name, tech, entry = self.boxes[key]
        x, y, w, h = self._box(key)
        c.setLineWidth(0.9)
        c.setStrokeColor(BLACK)
        c.setFillColor(BLACK if entry else colors.white)
        c.roundRect(x, y, w, h, 2.2 * mm, stroke=1, fill=1)
        c.setFillColor(colors.white if entry else BLACK)
        # Centre the text block (name 7.6 pt + tech lines 6 pt) vertically.
        name_h, line_h, gap = 7.6, 7.0, 2.2
        block = name_h + gap + line_h * len(tech)
        base = y + (h + block) / 2 - name_h * 0.78
        c.setFont("Poppins-Bold", 7.6)
        c.drawCentredString(x + w / 2, base, name)
        c.setFont("Poppins", 6)
        c.setFillColor(colors.HexColor("#DDDDDD") if entry else GREY)
        for i, t in enumerate(tech):
            c.drawCentredString(x + w / 2, base - name_h * 0.22 - gap - line_h * (i + 1) + 1.6, t)

    def _arrow(self, c, x1, y1, x2, y2, label=None, dashed=False, label_pos="above",
               label_dx=0.0):
        c.setStrokeColor(BLACK)
        c.setLineWidth(0.8)
        c.setDash(2.4, 1.8) if dashed else c.setDash()
        c.line(x1, y1, x2, y2)
        c.setDash()
        # arrow head
        import math

        ang = math.atan2(y2 - y1, x2 - x1)
        L, A = 4.2, math.radians(24)
        p = c.beginPath()
        p.moveTo(x2, y2)
        p.lineTo(x2 - L * math.cos(ang - A), y2 - L * math.sin(ang - A))
        p.lineTo(x2 - L * math.cos(ang + A), y2 - L * math.sin(ang + A))
        p.close()
        c.setFillColor(BLACK)
        c.drawPath(p, stroke=0, fill=1)
        if label:
            c.setFont("Mono", 5.6)
            c.setFillColor(BLACK)
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            if label_pos == "above":
                c.drawCentredString(mx + label_dx, my + 2.4, label)
            elif label_pos == "below":
                c.drawCentredString(mx + label_dx, my - 7.0, label)
            elif label_pos == "right":
                c.drawString(mx + 3.0, my - 2.0, label)
            elif label_pos == "left":
                c.drawRightString(mx - 3.0, my - 2.0, label)

    def draw(self):
        c = self.canv

        def right(k):
            x, y, w, h = self._box(k)
            return x + w, y + h / 2

        def left(k):
            x, y, w, h = self._box(k)
            return x, y + h / 2

        def top(k, dx=0.0):
            x, y, w, h = self._box(k)
            return x + w / 2 + dx, y + h

        def bottom(k, dx=0.0):
            x, y, w, h = self._box(k)
            return x + w / 2 + dx, y

        # main flow (solid)
        self._arrow(c, *right("web"), *left("api"), "/api + JWT")
        self._arrow(c, *right("api"), *left("pg"), "SQL, vector")
        self._arrow(c, *bottom("hub"), *top("api"), "Atom + HMAC", label_pos="right")
        self._arrow(c, *bottom("api"), *top("redis"), "enqueue", label_pos="right")
        self._arrow(c, *right("redis"), *left("worker"), "jobs")
        self._arrow(c, *top("worker"), *bottom("pg"), "writes", label_pos="right")
        self._arrow(c, *right("worker"), *left("ext"), "LLM, data")
        # secondary (dashed)
        self._arrow(c, *right("beat"), *left("redis"), "schedule", dashed=True)

        for k in self.boxes:
            self._draw_box(c, k)


def footer(canvas, doc):
    canvas.saveState()
    y = 12 * mm
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN_X, y + 4.2 * mm, PAGE_W - MARGIN_X, y + 4.2 * mm)
    canvas.setFont("Poppins-Bold", 7.6)
    canvas.setFillColor(BLACK)
    canvas.drawString(MARGIN_X, y, TITLE)
    w = pdfmetrics.stringWidth(TITLE + "  ", "Poppins-Bold", 7.6)
    canvas.setFont("Poppins", 7.6)
    canvas.setFillColor(GREY)
    canvas.drawString(MARGIN_X + w, y, SUBTITLE)
    canvas.drawRightString(PAGE_W - MARGIN_X, y, str(doc.page))
    canvas.restoreState()


# ── Content ──────────────────────────────────────────────────────────────
def build() -> None:
    cw = CONTENT_W
    s: list = []

    s += [
        P(TITLE, S_TITLE),
        P(SUBTITLE, S_SUB),
        P(META, S_META),
        Rule(cw, 0.8, BLACK, 5),
        Spacer(1, 3),
        Callout(
            "<b>In one line:</b> new uploads from finance YouTube channels go in; Carry "
            "transcribes them, extracts tickers and predictions with an LLM, and indexes every "
            "30-second clip for search; out comes a searchable, attributed record of who said "
            "what about a stock, with each call graded against real prices.",
            cw,
        ),
        Spacer(1, 2),
    ]

    # 1. Problem
    s += H1("1. Problem")
    s += [
        P(
            "Much of the conversation that shapes sentiment about a stock happens in long "
            "YouTube videos and on Reddit and X. Retail investors who do not follow these "
            "platforms for hours miss it, and even those who do cannot check who was right. "
            "The hard parts are practical: videos run 30-90 minutes, captions are often "
            "missing or appear hours after upload, a useful claim may be one sentence deep "
            "inside a video, and a call can only be graded after the market has moved."
        ),
        P(
            "Carry automates the chain. It detects uploads by push notification, obtains a "
            "transcript through three fallback tiers, extracts themes, tickers and testable "
            "predictions from each 30-second chunk, and makes everything searchable with "
            "answers that name the channel behind each claim. A daily job grades every call "
            "against Yahoo Finance prices. Two side engines add social-media sentiment "
            "(TickerFlow) and hedge-fund filings (HFI)."
        ),
    ]

    # 2. Architecture
    s += H1("2. Architecture")
    s += [
        P(
            "The web app calls a FastAPI service that answers reads directly from Postgres. "
            "All slow work (transcripts, LLM extraction, embeddings, grading) runs in a "
            "Celery worker fed through Redis, so a web request never waits on an LLM. "
            "Google's WebSub hub calls a public, signature-checked callback when a channel "
            "uploads. In production, Postgres, Redis, the API, worker and scheduler run as "
            "Docker containers on one GCP VM behind nginx; the frontend is on Vercel."
        ),
        KeepTogether([
            ArchDiagram(cw),
            P(
                "Legend: black box = entry point; solid arrow = main data flow; dashed "
                "arrow = scheduled work. Auth (Clerk) is checked by the API on every user "
                "request and is omitted for clarity.",
                S_NOTE,
            ),
        ]),
        small_table(
            [
                ["Component", "Language / tech", "Responsibility"],
                ["Web app", "TypeScript, Next.js 16, React Query",
                 "Search, dashboard, ticker and theme pages; Clerk sign-in"],
                ["API", "Python, FastAPI, SQLAlchemy (async)",
                 "~70 routes; JWT check; hybrid search; cached AI answers"],
                ["Worker + Beat", "Python, Celery, Redis",
                 "Discovery, transcript retries, LLM extraction, embeddings, grading"],
                ["Database", "PostgreSQL 16, pgvector",
                 "Relational data, GIN full-text index, HNSW vector index (384-dim)"],
                ["Models", "OpenAI API, FinBERT (ONNX), faster-Whisper",
                 "Extraction and answers; finance sentiment; local speech-to-text"],
            ],
            [0.18 * cw, 0.34 * cw, 0.48 * cw],
        ),
    ]

    # 3. Design concern
    s += H1("3. Key design concern: idempotent, retry-safe ingestion")
    s += [
        P(
            "Discovery has two sources that can report the same video: the WebSub push and "
            "an RSS poll every 6 hours that catches missed pushes. Both go through one "
            "discovery function, which inserts with " + code("ON CONFLICT DO NOTHING") +
            " on the unique YouTube video id, so a race creates one row and one job. "
            "Activity events carry a unique (event type, video id) key, so the feed never "
            "shows a duplicate."
        ),
        P(
            "Each video moves through explicit states (" + code("discovered") + " → " +
            code("awaiting_transcript") + " → " + code("ready_for_analysis") + " → " +
            code("processing") + " → " + code("completed") + " or " + code("failed") +
            "). A repeat notification for a video already processing or completed is "
            "ignored. Because captions often lag behind publication, a failed transcript "
            "fetch reschedules itself at 15 min, 1 h, 6 h and 24 h before the video is "
            "marked failed. The WebSub callback returns 204 immediately and leaves the work "
            "to the queue, so the hub never times out."
        ),
    ]

    # 4. Biggest challenge
    s += H1("4. Biggest challenge: a 15-20 second dashboard in production")
    s += [
        P(
            "In production the overview page took 15-20 s to load. Carry logs the duration of "
            "every API request, so I could audit real traffic instead of guessing. Over 7 "
            "days " + code("GET /api/themes") + " had p50 1.5 s, p95 40.1 s and max 55.9 s. "
            "Three causes stacked up. The theme-tree builder walked the tree with one query "
            "per node, 133 sequential queries per call, and returned about 1.1 MB when the "
            "dashboard needed one count. Each query crossed regions to the database "
            "(about 45 ms per round trip, so roughly 6 s of network time alone). And a "
            "single uvicorn worker meant the other dashboard requests queued behind it: a "
            "2-row channel list showed p95 30.5 s although its query runs in 0.15 ms."
        ),
        P("Design options", S_H2),
        small_table(
            [
                ["Option", "Trade-off"],
                ["Cache the full tree in Redis",
                 "Fast on a hit, but every miss still pays 133 queries and 1.1 MB"],
                ["Only add uvicorn workers",
                 "Stops other requests queueing, but each themes call stays as slow"],
                ["Move the database next to the API",
                 "Cuts each round trip, but keeps 133 of them and the large payload"],
                ["Rewrite as 2 queries + purpose-built endpoints, plus workers, gzip, indexes",
                 "Removes the root cause; needs backend and frontend changes"],
            ],
            [0.44 * cw, 0.56 * cw],
            bold_rows=(4,),
        ),
        P("The solution", S_H2),
        *bullets([
            "• <b>2 queries instead of 133.</b> Load all nodes in one query and ticker "
            "mappings with " + code("selectinload") + " in a second, then build the tree in "
            "memory with a parent-to-children map in O(n). Narrative nodes are excluded "
            "unless requested.",
            "• <b>Ask for what the page needs.</b> " + code("/api/themes/stats") + " returns "
            "counts per level; " + code("/api/dashboard/summary") + " replaces five separate "
            "dashboard calls with one.",
            "• <b>Serve it efficiently.</b> 4 uvicorn workers, nginx gzip, indexes on "
            "theme level and publish date, short Cache-Control headers, no retries on 401 "
            "and one shared auth-token request in the frontend.",
            "• <b>Co-location.</b> The database later moved onto the same VM as the API, "
            "removing the cross-region round trips.",
        ]),
    ]

    # 5. Core method
    s += H1("5. Core method: hybrid retrieval and call grading")
    s += [
        P(
            "Keyword search (Postgres " + code("ts_rank") + ") is exact for tickers and "
            "names; vector search (cosine distance on 384-dim embeddings) finds "
            "paraphrases. Each returns up to min(4 × limit, 100) candidates, merged by "
            "Reciprocal Rank Fusion, which needs ranks only, not comparable scores:"
        ),
        KeepTogether([
            Table(
                [[P(
                    "rrf(s) = Σ over the lists that contain s of 1 / (60 + position + 1)<br/>"
                    "accurate = sign(return_1w) matches call;  neutral: |return_1w| &lt; 2%<br/>"
                    "return_1w = (close_publish+7d − close_publish) / close_publish × 100",
                    S_CODE,
                )]],
                colWidths=[cw],
                style=[
                    ("BACKGROUND", (0, 0), (-1, -1), LIGHT),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ],
            ),
        ]),
        Spacer(1, 4),
        P(
            "A clip ranked 1st by keywords and 3rd by vectors scores 1/61 + 1/63 = 0.0323, "
            "ahead of a clip ranked 1st by keywords alone (1/61 = 0.0164): agreement between "
            "retrievers wins. At most 4 clips per video are kept, so one long episode "
            "cannot fill the page. An LLM answer is then written from at most 12 clips, "
            "must name the channel for every claim, has an 8-second timeout, and is cached "
            "for 24 h per normalised query. For grading, prices on weekends and holidays "
            "roll forward to the next trading day; a call whose week has not passed stays "
            "open and is re-checked daily."
        ),
    ]

    # 6. Results
    s += H1("6. Results")
    s += [
        P(
            "<b>How measured.</b> Latency figures come from Carry's own production request "
            "log over 7 days (20-27 Aug 2026), timed inside the API around each handler "
            "(auth, database and serialisation; not the network to the user). They are "
            "the <i>before</i> state; latency was not re-measured after the fix. Tests were "
            "run locally for this write-up; pilot feedback was collected informally."
        ),
        small_table(
            [
                ["Measure", "Value", "Note"],
                ["GET /api/themes p50 / p95 / max", "1.5 s / 40.1 s / 55.9 s", "78 requests, before fix"],
                ["Fastest successful /api/themes", "19.6 s", "matches the 15-20 s observed"],
                ["GET /api/channels p95", "30.5 s", "2-row table: queueing, not query cost"],
                ["Queries per themes call", "133 → 2", "counted from code before and after"],
                ["Dashboard API calls per load", "5 → 1", "single summary endpoint"],
                ["Automated tests", "130 passing", "pytest, offline"],
                ["Content in production", "5 channels, 100 videos", "plus 5 hedge funds in HFI"],
                ["Pilot users", "10", "qualitative feedback only"],
            ],
            [0.40 * cw, 0.28 * cw, 0.32 * cw],
        ),
        Spacer(1, 4),
        *bullets([
            "• <b>Round trips, not SQL, were the cost.</b> Single-table queries executed in "
            "under 2 ms, yet endpoints took seconds; query count, worker count and distance "
            "dominated.",
            "• <b>Logging made the fix targeted.</b> Per-request durations in the database "
            "pointed straight at one endpoint and showed its effect on its neighbours.",
            "• <b>The fix removes the cause by construction.</b> Two queries replace 133 "
            "regardless of load; the remaining work is confirming the new p95 from the same "
            "log.",
            "• <b>Early users see a real use.</b> A pilot user working near private equity "
            "called it a good fit for direct-equity investors and PMS and mutual-fund "
            "managers, and asked for one summary report per topic.",
        ]),
        P(
            "Caveat: all latency numbers above are pre-fix measurements; no post-fix "
            "latency has been recorded. The query-count and call-count reductions are "
            "counted from code, not timed.",
            S_NOTE,
        ),
    ]

    # 7. Tech stack
    s += H1("7. Tech stack")
    s += [
        small_table(
            [
                ["Area", "Technology"],
                ["Backend", "Python 3.12, FastAPI, Uvicorn, Pydantic v2, SQLAlchemy 2 (async), Alembic"],
                ["Jobs", "Celery + Celery Beat, Redis 7"],
                ["Data and search", "PostgreSQL 16, pgvector (HNSW), Postgres full-text search (GIN)"],
                ["AI / NLP", "OpenAI (extraction, answers, text-embedding-3-small), FinBERT ONNX, "
                 "faster-Whisper, LangGraph"],
                ["Ingestion", "YouTube Data API, WebSub, youtube-transcript-api, Supadata, yt-dlp, yfinance"],
                ["Frontend", "Next.js 16, React 19, TanStack Query, lightweight-charts, d3-hierarchy"],
                ["Auth", "Clerk (JWT verified server-side)"],
                ["Infra", "Docker Compose on a GCP VM, nginx + Let's Encrypt, Vercel, GitHub Actions"],
            ],
            [0.22 * cw, 0.78 * cw],
        ),
    ]

    # 8. Next
    s += H1("8. What I would improve next")
    s += bullets([
        "• <b>Topic summary reports.</b> The pilot's main request: per topic, the number of "
        "videos, the positive / neutral / negative split and week-on-week volume, built from "
        "data Carry already stores.",
        "• <b>Per-stage timing everywhere.</b> Record how long each step of search and video "
        "processing takes, and publish post-fix latency from the same request log.",
        "• <b>Managed database with automated backups.</b> Move Postgres off the single VM to "
        "a managed instance in the same region.",
        "• <b>Usage limits on LLM-backed routes.</b> Per-user rate limits in Redis now that "
        "signup is open.",
    ])

    s += [
        Spacer(1, 6),
        Rule(cw, 0.5, RULE, 3),
        P(
            f'Live at <a href="{LIVE_URL}" color="black"><u>{LIVE_URL}</u></a>: public beta '
            "with open signup (a free account is required to use the app).",
            S_BODY,
        ),
    ]

    doc = SimpleDocTemplate(
        str(OUT),
        pagesize=A4,
        leftMargin=MARGIN_X,
        rightMargin=MARGIN_X,
        topMargin=MARGIN_TOP,
        bottomMargin=MARGIN_BOTTOM,
        title="Carry: Project Write-up",
        author="Akshat Sipany",
        subject=SUBTITLE,
    )
    doc.build(
        s,
        onFirstPage=footer,
        onLaterPages=footer,
        canvasmaker=partial(Canvas, initialFontName="Poppins", initialFontSize=9.4),
    )
    print(f"wrote {OUT}")


if __name__ == "__main__":
    build()
