# dataBot: upload a spreadsheet, get an instant dashboard

Status: **built (2026-11-28).** Approved plan v3, with the changes listed at the end of this file. Progress and evidence: [PROGRESS.md](PROGRESS.md).
Visual direction: **preview C (editorial)**, approved 2026-11-27. Reference: `design-previews/c-editorial.html`.
"dataBot" is a working name, shown as a text wordmark with no invented logo.

Purpose: a portfolio demo for Fiverr clients. It has to prove two things in under a minute: this person builds polished web apps, and this person gets the numbers right.

---

## 1. What the visitor does

1. Lands on the front screen. Uploads a `.csv` / `.xlsx` file, or opens one of 3 samples (retail sales, website traffic, support tickets).
2. Sees the detected column types (date / number / category / text), each with example values, and can correct any of them.
3. Gets a dashboard **planned by an AI for this particular file**: a KPI row, then a trend if there is a date, then breakdowns. The AI chooses which charts fit the data (bar, histogram, donut, heatmap...) and how wide each one is.
4. Filters by date range and categories; every block and the summary update.
5. **Asks for a different view** in plain words ("tickets by priority", "show resolution time as a histogram"). The AI adds or replaces a block, and the visitor can remove it again.
6. Reads a 3–5 bullet summary. Every figure in it is highlighted and was checked against the calculated values. "How this was calculated" lists each figure with its formula.

---

## 2. How the dashboard is built

### The split: the AI decides *what* to show, code calculates *every number*

```
 column profile (calculated)          dashboard spec (JSON)               rendered dashboard
 ┌────────────────────────┐  AI      ┌─────────────────────────┐ code    ┌──────────────────────┐
 │ names, types, counts,  │ ───────▶ │ blocks: type, columns,  │ ──────▶ │ validator → packer → │
 │ ranges, top categories │ planner  │ size, question (title)  │ checks  │ compute → draw       │
 └────────────────────────┘          └─────────────────────────┘         └──────────────────────┘
        no rows ever                    picked from a fixed menu           pandas does the maths
```

1. **Column profile.** Code calculates a profile of the file: column names and types, row count, date span, distinct-value counts, min / max / median of number columns, and the top 10 values (with counts) of each category column. That profile is the only thing the planner sees. **Rows are never sent.**
2. **The planner (DeepSeek Flash)** replies with a dashboard spec in JSON mode, choosing only from the block catalogue below:
   ```json
   { "measure": {"column": "sales", "agg": "sum"},
     "filters": ["region", "channel"],
     "blocks": [
       {"type": "kpi_row", "kpis": ["total", "average", "latest", "change"]},
       {"type": "trend", "date": "month", "size": "full", "question": "Is the business growing?"},
       {"type": "bar", "category": "region", "size": "half", "question": "Which regions carry the total?"},
       {"type": "stacked", "x": "month", "series": "region", "size": "half", "question": "Where did the change come from?"},
       {"type": "performers", "category": "region", "size": "full"} ] }
   ```
3. **The validator** checks every block against its rules (below). It fixes what it can, such as a donut with 9 slices becoming a bar chart or an unknown column being dropped, and records each change in a "planner notes" list shown in the dev log. It also enforces the order from your brief: **KPIs first, then the trend, then breakdowns.**
4. **The layout packer** places blocks on a 12-column grid. The AI picks only `full` (12), `two-thirds` (8), `half` (6) or `third` (4). The packer fills rows exactly: when a row can't be filled, the last block widens. On phones every block is full width. This keeps the polish of preview C, with no ragged rows.
5. **Compute.** Code calculates each block's data with pandas, under the current filters.
6. **Draw.** The front end has one React component per block type, all in the preview C style.

### Block catalogue (each block knows what it accepts)

| Block | Needs | Rules the validator enforces |
|---|---|---|
| `kpi_row` | main measure | Always present and always first. 2–4 of: total, average, latest period, change vs previous, count, distinct count, max, min |
| `trend` | date + number | Line. Optional split by a category with ≤ 5 values (+ Other). Minimum size two-thirds |
| `bar` | category + number | Sorted, top 10 + "Other". Horizontal when labels are long |
| `stacked` | (date or category) + category + number | ≤ 5 series + Other; category over time, or category within category |
| `histogram` | number | 8–30 bins (Freedman–Diaconis), counts per bin |
| `donut` | category + additive number | Only parts of a whole (sum or count), only 2–5 slices, otherwise becomes `bar` |
| `heatmap` | two categories, or date (weekday × week / hour) | ≤ 12 × 31 cells; one-hue sequential scale |
| `scatter` | two numbers | Code samples ≤ 2,000 points; optional colour by a category with ≤ 3 values |
| `performers` | category + number | Top 5 and bottom 5 with share and change vs previous period |
| `table` | 1–2 categories + number | Aggregated pivot, ≤ 50 rows, sortable |

Every block also gets: a title written as a question (≤ 70 characters, **no digits allowed**, so no unchecked number can slip in through a title), a "View as table" toggle, and an ARIA description. A dashboard has at most 8 blocks plus the KPI row.

### When the AI isn't used

A **rules planner** written in code builds a sensible dashboard with no AI: KPIs, trend, top-10 bar, performers and breakdown, picked by the column-type rules in section 5. It is used when the AI is slow (over 8 s), fails, returns an invalid spec twice, or the daily cap is hit. The dashboard never fails to appear.

**Samples are planned once in advance.** Their AI-made specs are generated by a script, reviewed by me, and saved in `backend/samples/plans/`. The samples therefore load instantly and look the same every time, which matters for the demo video.

**Uploaded files:** the plan is cached for the dataset's lifetime under (dataset, column types, measure). Filtering doesn't call the AI again; changing a column type does.

### "Ask for a different view"

- A single text box under the dashboard title: *"Ask for a different view, e.g. tickets by priority"*. 200-character limit.
- The planner receives the column profile, the current spec and the request, and replies with one of: `add` block(s), `replace` a block, or `cannot` with a reason ("There is no column about customers in this file."). The reply goes through the same validator and packer.
- A new block appears with an accent rule on top for 3 seconds and a "Remove this view" button. The undo stack lets the visitor go back.
- **Safety:** the request is treated as untrusted text. The model can only reply inside the JSON schema, and can only reference columns that exist. Titles are length-limited, digit-free and rendered as plain text. The model never sees rows, so a request like "show me all the raw data" can at most produce an aggregated table.
- Limits: 10 requests a minute and 30 a day per visitor, counted toward the global daily AI cap.

### The summary: same accuracy rule as before

1. `facts.py` turns the computed KPIs and block results into a list such as `{id: "pop_change_pct", label: "Change, Mar vs Feb", value: -12.3, unit: "%", formula: "(41,200 − 46,980) ÷ 46,980"}`.
2. The summary model receives that fact list and nothing else, and must reply in JSON: `[{text, fact_ids}]`.
3. `numcheck.py` pulls every number out of each bullet ("12%", "1.2M", "$3,400", "4.5 hours", "−8.1%") and matches it against the facts, allowing for rounding: 12.3 matches "12%", but "15%" fails. Direction words are checked too: "dropped 12%" fails when the fact is +12%. Month and category names must appear in the facts.
4. A failed bullet is regenerated once with the reason, then dropped if it fails again. If fewer than 3 survive, they are topped up with template bullets built from the same facts, which pass by construction.
5. The UI highlights every checked figure, and the dialog lists label, value and formula for each.

### AI providers

| Role | Default | Switchable to | Setting |
|---|---|---|---|
| Dashboard planner + "Ask for a different view" | **DeepSeek Flash** (`deepseek-flash`, currently DeepSeek V4.1 Flash), JSON mode | any OpenAI-compatible model, or `rules` (no AI) | `PLANNER_PROVIDER`, `PLANNER_MODEL` |
| Summary | **DeepSeek Flash** too, so one API key runs the whole demo | `groq`, `anthropic` (`claude-haiku-5-5`), `template` | `SUMMARY_PROVIDER`, `SUMMARY_MODEL` |

- DeepSeek's API is OpenAI-compatible (`base_url=https://api.deepseek.com`), so it uses the `openai` Python SDK, which is what DeepSeek's own docs use. Groq uses the `groq` SDK, and Claude uses the official `anthropic` SDK.
- Temperature is kept low for the planner, so the same file gives the same dashboard.
- Cost: a plan is roughly 3,000 tokens in and 800 out. At DeepSeek's listed Flash rates that is a fraction of a cent per upload. Exact pricing changes, so it is checked against the live page before launch.

---

## 3. Architecture

```
 Browser (React + TS, ECharts)                       FastAPI (Python 3.12)
 ┌───────────────────────────┐   upload / sample     ┌──────────────────────────────────────────┐
 │ Front screen              │ ────────────────────▶ │ ingest → detect → profile → store (RAM)   │
 │ Column-type review        │ ◀── columns + profile │                                           │
 │ Dashboard (block grid)    │ ── spec + filters ──▶ │ planner (AI or rules) → validate → pack   │
 │ "Ask for a different view"│ ◀── blocks + data ─── │ compute blocks (pandas) → facts           │
 │ Summary + dialog          │ ── facts request ───▶ │ summary model → number-check → bullets    │
 └───────────────────────────┘                       └──────────────────────────────────────────┘
```

One container: a Node build stage compiles the React app, and FastAPI serves it plus `/api/*`. One port, one Uvicorn worker (the store lives in memory).

### API

| Method | Path | Does |
|---|---|---|
| `GET` | `/api/health` | Liveness check for Docker |
| `GET` | `/api/samples` | Lists the 3 samples |
| `POST` | `/api/datasets` | Upload a file. Returns `dataset_id`, row count, detected columns, profile |
| `POST` | `/api/samples/{name}` | Loads a sample. Same response as an upload |
| `PATCH` | `/api/datasets/{id}/columns` | Corrects column types; re-profiles the dataset |
| `POST` | `/api/datasets/{id}/plan` | Returns the validated, packed spec (cached; AI or rules, and which) |
| `POST` | `/api/datasets/{id}/ask` | "Ask for a different view": returns the new spec, or a `cannot` reason |
| `POST` | `/api/datasets/{id}/dashboard` | Takes spec + filters. Returns the data for every block |
| `POST` | `/api/datasets/{id}/summary` | Takes spec + filters. Returns checked bullets, the facts used, and how they were written |
| `DELETE` | `/api/datasets/{id}` | "Remove my file now" |

Errors always come back as `{code, message}`, with a message a non-technical person can act on.

---

## 4. Folder structure

```
dataBot/
├── PLAN.md · PROGRESS.md · README.md · DEMO_SCRIPT.md
├── .env.example · .gitignore · .dockerignore
├── Dockerfile · docker-compose.yml
├── design-previews/c-editorial.html     # approved style reference
├── backend/
│   ├── pyproject.toml                   # managed with uv
│   ├── app/
│   │   ├── main.py · config.py · api.py · schemas.py · errors.py
│   │   ├── store.py                     # in-memory TTL store + sweeper
│   │   ├── limits.py                    # rate limits, daily AI cap
│   │   ├── ingest.py                    # CSV/XLSX reading, limit checks
│   │   ├── detect.py                    # column type detection
│   │   ├── profile.py                   # the column profile sent to the planner
│   │   ├── blocks/                      # one module per block: rules + compute
│   │   │   ├── catalogue.py             # registry: what each block accepts
│   │   │   ├── kpi.py · trend.py · bar.py · stacked.py · histogram.py
│   │   │   └── donut.py · heatmap.py · scatter.py · performers.py · table.py
│   │   ├── planning/
│   │   │   ├── spec.py                  # pydantic schema for a dashboard spec
│   │   │   ├── rules_planner.py         # the no-AI planner / fallback
│   │   │   ├── ai_planner.py            # DeepSeek call for plan + ask
│   │   │   ├── validate.py              # block rules, ordering, fixes + notes
│   │   │   └── layout.py                # 12-column packer
│   │   ├── analysis/
│   │   │   ├── periods.py               # granularity, period-over-period, partial periods
│   │   │   ├── filters.py
│   │   │   └── facts.py                 # figures for the summary, each with id + formula
│   │   ├── ai/
│   │   │   └── providers.py             # DeepSeek / Groq / Anthropic / template clients
│   │   └── summary/
│   │       ├── prompt.py · numcheck.py · service.py
│   ├── samples/                         # 3 datasets + plans/ (pre-made AI specs)
│   ├── scripts/make_samples.py · scripts/plan_samples.py
│   └── tests/
├── frontend/
│   └── src/
│       ├── api/                         # typed client + response types
│       ├── blocks/                      # one component per block type + registry
│       ├── layout/                      # BlockGrid (12 columns → 1 on phones)
│       ├── components/                  # FrontScreen, ColumnReview, FilterBar, AskBox,
│       │                                # Summary, HowCalculated, ChartTable, Footer, states/
│       ├── charts/                      # ECharts setup + theme from the design tokens
│       ├── lib/format.ts
│       └── styles/                      # tokens.css, base.css
└── e2e/                                 # Playwright click-through + screenshots
```

---

## 5. Analysis rules (written down so they can be tested)

**Column detection** (`detect.py`), checked in this order, on non-empty values:
- *date*: already a datetime (Excel), or at least 90% of strings parse with one consistent format (ISO, `dd/mm/yyyy`, `Mar 2024`, `2024-03`). A column named like "year" holding integers 1900–2100 is also a date.
- *number*: numeric dtype, or at least 95% parse once currency symbols, thousands separators, `%` and `(negatives)` are stripped. ID-like columns (name contains "id" and every value is a unique integer) become *text*.
- *category*: at most 50 distinct values, or distinct values ≤ 20% of rows (capped at 1,000).
- *text*: everything else.
Each column gets a confidence score and 3 example values, so the review screen can show *why* a type was picked.

**Rules planner (no AI):** main measure is the first number column, preferring names like sales, revenue, amount, visits, sessions, tickets, count. Average is the default for names like hours, rate, score, % or time. It always produces KPIs + trend (if dated) + top-10 bar + performers + one breakdown.

**Period granularity:** the finest of day / week / month / quarter / year that is no finer than the data and gives at most 60 periods. The visitor can override it.

**KPIs:** a latest period that is incomplete (data ends mid-month) is labelled "partial month". When the previous period is zero or missing, the change shows "n/a" with the reason, never a made-up percentage.

**Filters:** date range (from / to) plus up to 3 category dropdowns, chosen by the planner and validated (categories with 2–50 values). From and To swap if reversed. One "Clear filters" control, disabled when nothing is filtered.

---

## 6. Limits and privacy

- 10 MB upload cap (checked while streaming) and 50,000 rows, with an error that names the actual problem:
  - "This is a .pdf file. Upload a .csv or .xlsx file."
  - "This file is empty." / "The file has column headers but no rows."
  - "No number columns found. The dashboard needs at least one column of numbers, like sales or counts."
  - "This file has 62,140 rows. The demo handles up to 50,000."
- The file is parsed in memory and kept in RAM for 60 minutes after last use, then deleted by a sweeper. Nothing goes to a database, and file contents are never logged. "Remove my file now" deletes it at once.
- **What leaves the server:** column names, types and summary statistics (counts, ranges, top category names) go to the AI provider to plan the dashboard, and calculated figures go to it to write the summary. Rows never do. The front screen says so plainly: *"Read in memory and deleted within an hour. Column names and totals are sent to an AI model to plan the charts; your rows are not."*
- Rate limits per visitor IP (`X-Forwarded-For` trusted only when `TRUST_PROXY=true`): uploads 10/min, dashboard recomputes 120/min, plans 10/min, "Ask for a different view" 10/min and 30/day, summaries 5/min and 20/day. A global daily AI cap (`AI_DAILY_CAP=500` calls by default) applies on top. Past the cap, the rules planner and template summary take over, and the page says so.
- `.env` holds secrets (`DEEPSEEK_API_KEY`, optional `GROQ_API_KEY`, `ANTHROPIC_API_KEY`) and is git-ignored; `.env.example` lists every setting with safe defaults.

---

## 7. Design: preview C, editorial

**Design read:** a data tool for small-business owners arriving from Fiverr, judging whether the seller can build something trustworthy. Built in an editorial style after nomadgroup.io (inspiration, not a copy). Dials: **ENERGY 2 / RHYTHM 2 / MOTION 1**.

**The one decision on screen:** "is my business up or down, and why?" So the KPI row is always the focal point and the trend always follows it, whatever the AI plans.

### Tokens (taken from the preview)

| Role | Value | Reason |
|---|---|---|
| Ink (dark sections) | `#0c0c0d`, text `#eeede8`, muted `#9d9a93` (6.96:1) | Frames the front screen and the summary |
| Paper (dashboard) | `#f4f2ec`, text `#0d0d0e`, muted `#5f5c56` (5.95:1) | Warm, low-glare surface for reading long numbers |
| Accent | `#d4df45` highlighter | Marks only what matters: the latest period, verified summary figures, active filters, a newly added view, focus on ink |
| Up / down on paper | `#4d6a12` / `#a63d1c` (5.5:1, 5.7:1) | Always paired with ▲ ▼ and a sign, never colour alone |
| Categorical series | `#3e64c4`, `#8a9410`, `#7a4f9f`, `#c3502f` | Passes the colour-blind and contrast validator on paper; a 5th slot is folded into "Other" |
| Single-series marks | Ink line / ink bars; the top bar solid, the rest `#6c685f` | Editorial charts: one ink colour, the accent saved for meaning |
| Heatmap | One-hue ramp from paper to ink-blue, validated as sequential | Magnitude reads light to dark |

### Type
- **Newsreader 300** for headings, block questions and big KPI figures, with italics on the phrase that matters.
- **IBM Plex Sans** for prose and controls.
- **IBM Plex Mono** for data labels, table figures and axis ticks (even-width digits).

### Components and patterns
- Square corners (1 px radius), hairline rules, no shadows. Blocks are separated by a hairline rule above each block title, as in preview C, not floating cards.
- **Identity motif:** the highlighter, worn by each figure that passed the number check.
- **Block grid:** 12 columns with a 56 px gutter on desktop and one column on phones. Every block keeps a fixed height per size while loading, so the page never jumps.
- **Ask box:** a ruled input on paper beside the dashboard title, with a mono hint line. While it works it reads "Planning a new view"; a `cannot` answer appears under it in plain words.
- **Detected-columns strip** becomes the column-type review, with a type dropdown per cell.
- Front screen and summary on ink; dashboard on paper; footer on ink with the "Demo only" note.
- A planner badge in the dashboard header says which planner made the page: "Planned by DeepSeek Flash" or "Planned by rules (AI limit reached)". It is a real status, so it stays honest when the fallback runs.
- Fixed two-tone theme with no light/dark toggle: the ink/paper contrast is the identity.
- Motion: hover and focus states, plus the 3-second accent on a newly added block. Everything respects `prefers-reduced-motion`.

### Decisions on patterns borrowed from the reference
- Uppercase mono labels: kept, as data labels only. No arrows on buttons. No em dashes anywhere. Not taken: their map art, logo bar, testimonials, layout and Geist fonts.

### States (every data view)
- **Empty:** the front screen itself; "No rows match these filters. Clear filters to see all 1,240 rows."
- **Loading:** each block keeps its size, with a quiet label naming what is loading ("Planning the dashboard", "Calculating").
- **Error:** says what failed and what to do next, with a retry button or a link back to the upload.
- **AI-specific:** "Planned by rules: the AI did not answer in time" / "Written by template: the daily AI limit was reached".

### Accessibility and phone
- Every block has "View as table" and an ARIA description; the trend can be read with the arrow keys.
- Logical tab order, visible focus (accent on ink, ink on paper). Dialogs trap focus, close with Escape and return focus to their button. New blocks are announced through a polite live region.
- 44 px minimum tap targets; no horizontal overflow at 360 px.

---

## 8. Build steps (each one tested; PROGRESS.md updated during and after)

| # | Step | How it is tested |
|---|---|---|
| 1 | Scaffold: folders, `git init` (no commits unless you ask), `.gitignore`, `.env.example`, uv project, Vite app, `/api/health`; delete previews A and B | Health endpoint returns ok; `npm run build` passes |
| 2 | Sample data generator → 3 seeded datasets (retail `.xlsx`, traffic `.csv`, tickets `.csv`) | Row counts, columns and types asserted; same output every run |
| 3 | Ingest + limits + error messages | pytest: wrong type, empty, headers only, too big, too many rows, no number column, bad encoding |
| 4 | Column detection, override, column profile | pytest: each type, messy numbers, ID columns, Excel dates, year columns; the profile holds no rows |
| 5 | Periods, filters, KPIs, period-over-period | pytest on hand-checked tables: KPI maths, period change (normal, partial, zero previous, single period) |
| 6 | Block catalogue: rules + compute for all 10 blocks | pytest per block: correct maths, top 10 + Other, bins, donut-to-bar fallback |
| 7 | Spec schema, validator, layout packer, rules planner | pytest: bad specs fixed or rejected with notes; ordering enforced; rows always sum to 12; no digits in titles |
| 8 | AI layer: DeepSeek client, AI planner, "Ask for a different view", timeouts and fallback; pre-plan the samples | pytest with a mocked model (valid, invalid, slow, injection attempt); one live DeepSeek call if the key is set |
| 9 | Facts + number-check + summary service + daily cap | pytest: number formats, rounding, wrong direction, invented number dropped, regeneration, top-up to 3 |
| 10 | API routes + TTL store + rate limits | TestClient: upload → plan → dashboard → ask → summary flow, expiry, delete, 429 |
| 11 | Front end: tokens, fonts, front screen, upload, samples, column review, error states | Vitest for formatters; manual run against the API |
| 12 | Block components + grid + filters + table views | Playwright: every block type renders; filters change every block; phone stacking |
| 13 | Ask box, summary, highlighter, "How this was calculated" dialog, footer | Playwright: ask adds and removes a block; `cannot` message; dialog keyboard behaviour |
| 14 | Phone + accessibility pass | Playwright at 360 px and 1440 px; keyboard-only run; contrast tool on every colour; reduced motion |
| 15 | Dockerfile + docker-compose | `docker compose up --build`, then the click-through against the container |
| 16 | README with screenshots, 60-second demo script, final delivery check (antislop gate) | Screenshots captured by Playwright from the running app |

The demo script now also shows the ask box: type "tickets by priority" and watch the block appear.

---

## 9. Defaults chosen (tell me if any is wrong)

- DeepSeek Flash writes the summary too, so the demo needs only one API key. Groq or Claude Haiku can still be switched on for the summary.
- Sample data is synthetic and labelled as such on screen. No figures are invented anywhere else.
- Currency: none assumed. A symbol is shown only when the header or values carry one (`$`, `€`, `₹`, `£`).
- English only, numbers formatted `1,234,567.8`.

---

## 10. Changes made during the build

| Change | Why |
|---|---|
| React 19 instead of 18 | The Vite template ships 19; every library used supports it |
| Summary limit 12/min per visitor instead of 5 | The summary refreshes after filter changes; the daily AI caps still guard cost |
| Dropped the "distinct count" KPI | It needs its own column choice; the table block covers it |
| Ask box sits below the charts, not in the header | New views appear at the bottom, so the box sits next to them; on phones the KPIs stay near the top |
| Column review and filters fold on phones | Keeps "KPIs first" true on a 375 px screen |
| Few categories split into top and bottom halves (5 regions → top 3, bottom 2) | With "top 5" alone the bottom table was empty |
| Change colours follow meaning: for hours, costs, bounce rate, "down" is green | Resolution time falling 9% was showing as red |
| Retail sample: March 2025 now falls 10% overall (North −51%) | Matches your brief's example "Sales dropped 12% in March, mostly in the North region" |
| Front screen draws its chart in plain SVG; the dashboard code loads only when a file opens | Front-screen script 299 KB → 83 KB gzipped (from the build output) |
| Fifth chart colour (teal) and a darker olive | Five series need five validated colours, each at least 3:1 on paper |
| New endpoints: `GET /api/config`, `GET /api/samples/retail_sales/preview` | The page states which AI is active, and the front-screen chart uses real sample figures |
| DeepSeek thinking set per job: planner `low`, summary `off` (`PLANNER_THINKING`, `SUMMARY_THINKING`) | Measured live: with thinking on, summaries took 6 to 11 s and thinking tokens filled the reply limit, so every summary was cut off and fell back to the template. Off: about 1.5 s, all bullets passed. Planning with thinking off was fast but needed many validator fixes; `low` takes about 5 s with clean plans |
| Planner timeout 8 s → 15 s; no SDK retries; reply limits raised (thinking counts against them) | A timed-out call was retried by the SDK, doubling the wait to about 17 s |
| "What moved the change" is computed with the KPI change, over the plan's filter categories | It used to come only from a performers or stacked block; DeepSeek's retail plan has neither, so the summary couldn't name North |
| Dashboard titles keep just the subject ("Sales Performance", not "... Dashboard") | The page shows "<subject>, over time." |
| A block that spells out the dashboard's own measure counts as the same view | Live, "sales by channel as a donut" replaced the existing donut with an identical one |
| The ask box's example suggests a view that isn't on the page yet | The example asked for a donut that was already there |
| AI failures are logged (reason only, no data) | They were silent, which hid the cut-off summaries |
| WhatsApp link and its "Want a custom dashboard?" line removed from the footer | Your call after review: not needed |
