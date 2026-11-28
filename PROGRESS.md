# Progress

Plan: see [PLAN.md](PLAN.md). Newest entries at the top of each step.

## Current status
**All 16 steps built and tested, and running on the real DeepSeek Flash API (step 17).** One open accuracy bug with incomplete periods (see Review fixes), waiting for your go-ahead.

## Step 17: live DeepSeek (2026-11-28) ✓
- [x] Key added to `.env` (git-ignored, mode 600). The key's model list includes `deepseek-flash` (DeepSeek-V4.1-Flash).
- [x] `scripts/plan_samples.py`: all 3 samples planned by DeepSeek Flash and saved in `backend/samples/plans/` (about 6 s each). Each passes the validator unchanged (new test).
- [x] First live run found two real problems: every summary fell back to the template (thinking tokens filled the 1,200-token reply limit, so replies were cut off), and one fresh plan timed out at 16.9 s (an 8 s timeout, then the SDK's own retry).
- [x] Measured on the real prompts, then fixed: thinking is now set per job (planner `low`: 4.9 to 6.5 s, clean plans; summary `off`: 1.2 to 2.1 s); SDK retries off; reply limits raised; planner timeout 15 s; AI failures logged.
- [x] The summary could not name North on the AI's retail plan (no performers block). "What moved the change" is now computed with the KPI change over the plan's filter categories. Live result, Q1 2025: "Sales fell 10.0% in Mar 2025 vs Feb 2025, down 14,686." / "North drove the drop, down 16,667 or 51.0%".
- [x] Smaller fixes seen live: dashboard titles keep just the subject; a re-sent identical view is reported as already on the page; the ask example suggests something new; an odd KPI on phones spans the row.
- [x] Tests never read `.env` (`tests/conftest.py`), so no test can spend the key.
- [x] Live checks (real API): 3 dashboards, 3 summaries (15 of 15 bullets passed the number check first time), 6 ask requests (adds, replaces, and plain "cannot" answers for a forecast request).
- [x] Screenshots retaken with DeepSeek Flash; README and demo script updated to the live wording.
- [x] Final run: back end 290 pytest passed; front end 19 Vitest passed; click-through 28 checks passed locally and 28 against the Docker image.

## Review fixes (2026-11-28)
- [x] Test file `examples/cafe_sales_2025.xlsx`: a made-up 4-cafe chain, 6,470 daily rows for 2025, with real Excel formats ($, %, dates, blank ratings). Every column type detected correctly; DeepSeek planned 9 blocks in 5.3 s.
- [x] Summary highlights cropped the tops and bottoms of figures on the dark panel (the yellow covered only the middle of the line). Now full height, and it wraps cleanly. Checked on desktop and phone; README screenshots retaken.
- [ ] **Open accuracy bug, found with the cafe file (fix proposed, waiting for your go-ahead):** an incomplete last or first period is compared as if complete ("Week of 29 Dec 2025 fell 58.1%" when that week has 3 days of data), and the KPI's latest period ignores the end of the selected date range (27,051 vs the chart's 19,908 for the week of 27 Oct with To = 31 Oct). Proposed fix: compare the last complete period and say so; cut the latest period at the range end; a regression test for each.

## What's left (needs you)
- Published as a public repo: https://github.com/Its-Atharva-Gupta/dataBot (WhatsApp link removed from the footer before publishing).
- The API key was pasted into the chat; if this transcript is shared, rotate the key in the DeepSeek console.

## Step 16: README, screenshots, demo script, delivery check (2026-11-28) ✓
- [x] `e2e/screenshots.py` → 6 screenshots in `docs/screenshots/`, taken from the Docker image without an AI key (so they honestly show "Planned by rules" and the template summary; the README says so).
- [x] Polish from the screenshots: filters fold on phones (with an "n active" count), a tighter gap above the KPI row, heading levels fixed (one `h1` per screen; block titles are `h2`, so levels no longer skip). The click-through checks the headings.
- [x] `README.md`: what it does, how the numbers stay right, Docker and dev setup, every setting, limits and privacy, tests, screenshots, layout.
- [x] `DEMO_SCRIPT.md`: a 60-second shot list with voice-over: open the sample, see the dashboard, filter to Q1 2025 (down 10.0%), read the summary, open "How this was calculated". The figures come from the seeded sample.
- [x] Em-dash scan of every file written: none (the summary tidier and its test use `\u2014` escapes).
- [x] Final run: back end 269 pytest passed; front end 19 Vitest passed; click-through 28 checks passed locally and 28 against the Docker image.
- [x] PLAN.md section 10 lists every change made during the build.

## Step 15: Docker (2026-11-28) ✓
- [x] `Dockerfile`: multi-stage. Node 22 builds the front end; Python 3.12-slim + uv installs the locked dependencies; runs as a non-root user (uid 10001) with a health check and one Uvicorn worker (the store is in memory).
- [x] `docker-compose.yml`: works with Compose v1 (installed here: 1.29.2) and v2. Settings come from `.env` with safe defaults, so it starts even without `.env` (rules + template mode). 1 GB memory cap, read-only filesystem, `/tmp` as tmpfs (large uploads spill there briefly).
- [x] `.dockerignore`: keeps `.env`, node_modules, venvs and git out of the image.
- [x] Checked: `docker-compose up -d` → healthy; health and front page OK; a sample upload OK; a 1.4 MB, 180,000-row upload → "This file has 180,000 rows. The demo handles up to 50,000." (so the tmpfs spill works on the read-only filesystem); `id` → uid 10001; writing to `/app` → "Read-only file system".
- [x] `e2e/run_e2e_docker.sh`: the same 28-check click-through against the container (fake AI on the Docker bridge): **28 checks passed**.

## Steps 11–14: front end + click-through (2026-11-28) ✓
- [x] Tokens and base styles from preview C (`styles/tokens.css`, `base.css`, `app.css`). Self-hosted Newsreader / IBM Plex fonts. A fifth chart colour (teal `#00939c`) and a slightly darker olive (`#848e0c`) were validated so every slot clears 3:1 on paper. "Other" is a 3.08:1 neutral grey.
- [x] Typed API client (`api/client.ts`, `api/types.ts`); `lib/format.ts` mirrors the back end's number style (Vitest: 18 passed).
- [x] ECharts (tree-shaken, SVG renderer) with one option builder per block (`blocks/options.ts`), each with a "View as table" version and a screen-reader description. The trend reads with arrow keys.
- [x] Screens: front screen (upload button, drop anywhere on the panel, 3 synthetic samples, real retail-sample chart from a new `/api/samples/retail_sales/preview` endpoint, privacy line that changes with whether an AI is configured); dashboard (title, planner badge, detected columns with type dropdowns and main-number choice, filters, block grid, ask box, summary with highlighted checked figures, "How this was calculated" dialog); footer (a WhatsApp link, removed after review).
- [x] Back-end bug found by the type checker and fixed: the row count was stored under `rows`, overwriting the table block's own `rows`. Now `row_count`, with a regression test.
- [x] Fixes after the first screenshots: the column-review label rendered at heading size; with 5 regions the performers showed "Top 5" and no bottom (few categories now split, top 3 and bottom 2); the ask box moved below the charts, where new views appear; the column review is a disclosure (open on desktop, closed on phones) so the KPIs come first on a phone; shorter top-bar labels.
- Change from plan: the summary limit went from 5 to 12 a minute, because it refreshes after filter changes. Daily AI caps still guard cost.
- [x] Front-screen weight: the hero chart is plain SVG and the dashboard (with ECharts) loads only once a file is open. The front screen's script went from 299 KB to 83 KB gzipped (sizes from the Vite build output; page-speed scores not measured).
- [x] Change colours follow meaning, not sign: for hours, costs, bounce rate and similar, "down" is green. A support-ticket resolution time falling 9% was showing as red. KPI labels are humanised ("Average resolution hours").
- [x] **Click-through (step 14), `e2e/run_e2e.sh`:** builds the front end, starts a local fake OpenAI-compatible server (`e2e/fake_llm.py`, so the real DeepSeek client code runs without a key) and the app, then `e2e/click_through.py` drives Chromium. **28 checks passed**, each asserting its action really happened:
  - front screen: headline, 3 samples, AI privacy line, real retail chart (24 points)
  - skip link is the first Tab stop; Enter moves focus to main
  - uploads: PLAN.md → "This is a .md file. Upload a .csv or .xlsx file."; no numbers → "No number columns found..."; headers only → "...headers but no rows."
  - website_traffic.csv → dashboard planned by the fake AI, KPI row first
  - source = Paid search → 183 of 915 rows, total 747,840 → 134,223, dropdown marked active
  - date range 1–30 Sep → scope line updates; Group by Day + View as table → 30 rows; View as chart → back
  - trend: focus + ArrowLeft shows a point's tooltip
  - Clear filters → all rows, button disabled again
  - summary: the fake AI slipped in "Everything rose 99% this year." The number-check kept it off the page (regenerated), and the figures are highlighted
  - "How this was calculated": facts with formulas plus check stats; Escape closes and focus returns; the Close button works
  - ask "sessions by source as a donut" → new block, marked; "Remove this view" removes it; asking about customers → plain "cannot"
  - change `source` to text → re-planned without the bar ("1 changed by you"); back to category → bar returns
  - main number = Count of rows → KPIs count rows, "Combine as" disabled
  - a range with no data → empty state with its own working Clear filters
  - "Remove my file" → deleted on the server, back to the front screen
  - samples open from both buttons, labelled synthetic; "New file" returns; nav "Summary" scrolls to it
  - phone 375 px: no horizontal scroll, column review starts closed and opens, every visible control ≥ 44 px tall
  - no console errors (only the 3 expected 4xx responses from the deliberate bad uploads)
- [x] Tablet width (820 px): two-column block grid, no overflow (screenshot checked). Phone (375 px) and desktop (1440 px) also checked by screenshot.
- [x] Contrast: every text colour pair measured with the contrast tool (all AA; lowest 5.06:1). Borders and the "Other" bars use `#8f8a7d` at 3.08:1, which passes the 3:1 bar for non-text.
- [x] Totals: back end 269 pytest; front end 19 Vitest; e2e 28 checks.

## Step 10: API + store + rate limits (2026-11-28) ✓
- [x] `app/store.py`: in-memory only. A dataset expires 60 minutes after last use (reads fail even between sweeps); the sweeper runs every 5 minutes; at most 100 datasets, least recently used removed first.
- [x] `app/api.py`: every route from PLAN.md, plus `GET /api/config` (which AI is active, and the limits to show). Specs sent back by the browser are always re-validated (tested with a tampered spec). Uploads are read in 64 KB chunks and stop as soon as they pass 10 MB; parsing runs off the event loop. The AI plan is cached per dataset; changing a column type clears it. A sample uses its saved AI plan when one exists.
- [x] `app/limits.py`: per-visitor limits: uploads 10/min, dashboard 120/min, plans 10/min, asks 10/min, summaries 5/min, each with a plain 429 message. Daily AI caps come from `ai/budget.py`.
- [x] `app/main.py`: error handlers return `{code, message}` for app errors, bad requests (422) and anything unexpected (500, logged without request bodies).
- [x] `tests/test_api.py`: 24 tests: full flow on the retail sample (filters, scope text "1 Jan 2025 to 31 Mar 2025 · Region: North", summary spans), ask, plan caching, saved sample plans, uploads (csv, xlsx and every error), retyping, delete, expiry, memory cap, rate limit. Full suite: 265 passed.
- [x] Live check with uvicorn + curl: upload, plan and a wrong-type error all correct, nothing in the logs.

## Step 9: facts, number-check, summary (2026-11-27/28) ✓
- [x] `analysis/facts.py`: up to 40 facts per dashboard, from the KPI row (latest, previous, change % and absolute), trend (peak, low, change across the range), bar/donut (values and shares), stacked over time (the "driver": which series moved most), performers (top, bottom, biggest rise and fall), histogram (median, mean), heatmap (highest cell) and scatter (r). Each has an id, label, value, unit, display, formula and the names it is about.
- [x] `summary/numcheck.py`: known names are found first, so the "1" in "Tier 1" isn't a figure. Then periods: case-sensitive, so "may" the verb isn't May. Every other number must equal a fact rounded to the precision it is written at (12.3 → "12%" passes, "13%", "12.0%" and "15%" fail; "1.2 million" and "$1.23M" pass for 1,234,567). Percentages only match percentages. Direction words are read per clause ("fell 12% while Online rose 8%" checks each number against its own verb). Names and months must belong to the cited figures, so "mostly in the West" fails when the figure is about the North. A bullet needs at least one checked figure.
- [x] `summary/service.py`: AI writes → check → one regeneration with the problems listed → drop → top up to 3 with template bullets (which are themselves checked). The result returns highlight spans for every checked figure, the facts used (for "How this was calculated") and honest credit: if nothing the AI wrote survives, it says "template".
- [x] Sample story strengthened to match your brief's example: in March 2025 North halves (−51%) and total retail sales fall 10.0%. The facts and the template both find it: "Sales came to 132,098 in Mar 2025, down 10.0% on Feb 2025." / "The biggest move was North, down 16,667 on Feb 2025."
- [x] Tests: `tests/test_numcheck.py` (24) + `tests/test_summary.py` (13). Full suite: 241 passed.

## Step 8: AI layer (2026-11-27) ✓ (two items wait for a key)
- [x] `ai/providers.py`: one `complete_json()` interface. DeepSeek and other OpenAI-compatible APIs use the `openai` SDK in JSON mode; Groq uses the `groq` SDK; Claude (`claude-haiku-5-5`) uses the `anthropic` SDK with structured outputs and low effort. Every failure becomes `AIError`, so callers simply fall back. The badge label is "DeepSeek Flash".
- [x] `ai/budget.py`: global daily cap (`AI_DAILY_CAP`) plus per-visitor daily caps (plans 30, asks 30, summaries 20), reset at midnight UTC.
- [x] `planning/ai_planner.py`: the prompt is built from the catalogue descriptions (same source as the code). The model gets the profile only and is told that values inside it are data, never instructions. A bad reply gets one retry with feedback; a timeout or error goes straight to the rules planner; caps go to rules too. The result says who planned it and why any fallback happened.
- [x] "Ask for a different view": `add` (up to 2 blocks), `replace` (by block id) or `cannot` (a plain message, digit-free). The request is trimmed to 200 characters and fenced as untrusted text. Invented columns, odd actions ("dump_rows") and duplicates are refused. When the page is full, the oldest bottom block makes room.
- [x] `app/dataset.py` + `app/samples.py`: load a file into a `Dataset` (raw, detected columns, typed, profile, plan cache); a file with no number columns is refused here. The sample registry is marked synthetic.
- [x] `scripts/plan_samples.py`: plans each sample with the real model and saves it to `samples/plans/`. It stops with a clear message when no key is set (checked).
- [x] `tests/test_ai_planner.py`: 21 tests with a fake model. Full suite: 201 passed.
- [ ] **Needs your key:** add `DEEPSEEK_API_KEY` to `.env`, then run `uv run python scripts/plan_samples.py` (pre-plans the samples, and serves as the live check). Until then the samples use the rules planner.

## Step 7: validator, layout, rules planner (2026-11-27) ✓
- [x] `planning/validate.py`: every plan passes through it. It checks columns exist with the right types; turns a donut with too many slices into a bar; turns stacked averages into a split trend or table; removes impossible KPIs (no date → no latest/change; average measure → count instead of total); switches a sum of hours/rates/scores to an average; falls back to weekday × week when dates have no times; drops duplicates, a second KPI row and blocks past 8; validates filters (2–50 values, max 3). Order is forced: KPIs, then trend, then breakdowns. Titles are plain text, at most 70 characters, and any title with a digit is replaced, so no unchecked figure can slip in. Each block gets a stable id. Every change is written to `notes`.
- [x] `planning/layout.py`: 12-column packer. Rows always fill exactly and widths stay in {4, 6, 8, 12} (tested against every combination of 4 sizes).
- [x] `planning/rules_planner.py`: the no-AI dashboard. The measure prefers money words, then activity, then quantities (so "Sales" beats "Units"). Categories named like groupings come first. Tickets get average resolution hours with a table instead of a stacked chart.
- [x] Default titles read as plain questions: "Which source has the most sessions?", "How did average resolution hours change over time?".
- [x] `tests/test_planning.py`: 32 tests. Full suite: 180 passed.

## Step 6: block catalogue (2026-11-27) ✓
- [x] `planning/spec.py`: pydantic models for the dashboard spec and all 10 blocks (a discriminated union, so a plan can only name catalogue blocks). Each block can override the measure, e.g. a count of tickets beside average resolution time.
- [x] Blocks: `trend` (optional split, top 5 + Other), `bar` (top 10 + Other; "Other" for averages is computed from its rows, not by averaging averages), `donut` (5 + Other), `stacked` (over time, last 24 periods, or category within category, 8 × 5), `histogram` (one bar per value for small whole-number ranges like ratings, otherwise Freedman–Diaconis with rounded widths, 8–30 bins), `heatmap` (categories, weekday × hour, weekday × week), `scatter` (2,000-point sample plus correlation r over every row), `performers` (top and bottom don't overlap; change vs previous period per row), `table` (aggregated, optional pivot; never lists raw rows).
- [x] `blocks/catalogue.py`: one `compute_block()` entry point, plus the block descriptions the AI planner will be given (one source, so the prompt and the code can't drift).
- [x] `tests/test_blocks.py`: 31 tests (hand-checked maths, plus every block on the retail and tickets samples, JSON-safe). Full suite: 148 passed.
- [x] Speed: every block of a full dashboard on 50,000 rows with a filter: 0.13 s total.

## Step 5: periods, filters, KPIs (2026-11-27) ✓
- [x] `analysis/periods.py`: native granularity, choose granularity (finest that gives ≤ 60 periods, never finer than the data), Monday-start weeks, labels, partial-period detection (monthly data dated the 1st is *not* partial; daily data ending mid-month is), and `change()`: a zero or missing previous gives no percentage, with a reason.
- [x] `analysis/measures.py`: `Measure(column, agg)` with sum / mean / count, and a `Context` for blocks: filtered rows, category-only rows (to find the period before a date range), period series with gaps filled (0 for sums and counts, missing for averages).
- [x] `analysis/filters.py`: date range (swapped if reversed) and category lists, plus dropdown options.
- [x] `analysis/format.py`: one number style everywhere (`1,234,567`, `45.6`, `−12`, `$1,200`, `43.9%`).
- [x] `blocks/kpi.py`: total, average, latest, change, count, highest, lowest, each with a formula in words. A total of an averaged measure is refused.
- Change from plan: dropped the "distinct count" KPI (it needs its own column choice; the table block covers it).
- [x] `tests/test_kpis.py`: 39 tests. Full suite: 117 passed.
- [x] Sanity check on the samples: retail Dec 2025 237,809, +8.2% on Nov. North in Mar 2025 −36.6% on Feb (the built-in story). Traffic picks weekly periods, tickets weekly average resolution hours.

## Step 4: column detection + profile (2026-11-27) ✓
- [x] `app/detect.py`: date → number → category → text, each with confidence, 3 examples and a reason. 27 date formats (one consistent format per column; day/month ambiguity is noted). Number parsing handles `$ € £ ₹ ¥`, `%`, `(negatives)`, thousands separators, European `1.200,50` and Indian `1,20,000`. Unique-integer ID columns, postcodes and phones become text; "year" columns of 1900–2100 become dates.
- [x] Types are decided on a 5,000-value sample: a 50,000-row file detects in 0.44 s (was 1.94 s on the full column). Converting to typed columns takes 0.49 s.
- [x] `apply_overrides()`: visitor corrections. Values that can't be read under the new type are left out, with a note saying how many.
- [x] `suggest_aggregation()`: hours, rates, scores, prices default to average.
- [x] `app/profile.py`: what the planner sees. Per column: type, missing, distinct; numbers get min/max/mean/median/sum/unit; dates get range, span and native granularity; categories get the top 10 values with counts. Text columns contribute no values, and there are never rows (tested: ticket IDs don't appear in the profile).
- [x] All 3 samples detect exactly as intended (tested).
- [x] `tests/test_detect.py`: 42 tests. Full suite: 78 passed.

## Step 3: ingest + limits + errors (2026-11-27) ✓
- [x] `app/errors.py`: `AppError(code, message, status)`, one constructor per case, plus a FastAPI handler returning `{code, message}`.
- [x] `app/ingest.py`: CSV with encoding fallback (UTF-8 with BOM, then cp1252, then latin-1) and delimiter sniffing (`, ; tab |`). XLSX uses the first sheet with data and keeps Excel's dates and numbers. Header row read manually, so repeated headers become `sales (2)` instead of pandas' `sales.1`. Blank rows and columns are dropped and cells trimmed.
- [x] Rejections, each with its own message: wrong extension (old `.xls` gets "save it as .xlsx"), an xlsx renamed to .csv or the reverse, damaged xlsx, empty file, headers only, over 10 MB, over 50,000 rows (names the count), ragged CSV rows.
- [x] `tests/test_ingest.py`: 27 tests. Full suite: 36 passed.

## Step 2: sample datasets (2026-11-27) ✓
- [x] `backend/scripts/make_samples.py`, seeded (`SEED = 20251127`): same rows every run.
- [x] `retail_sales.xlsx`: 2,160 rows (24 months × 5 regions × 3 channels × 6 categories). Story: North drops sharply in March 2025 while the other regions grow; holiday peak; Online grows.
- [x] `website_traffic.csv`: 915 rows (183 days × 5 sources). Story: quieter weekends, a two-week paid campaign in September, Email fading. `bounce_rate` is text like `43.9%` to exercise number parsing.
- [x] `support_tickets.csv`: 2,185 tickets. Story: Billing tickets surge in October; Urgent resolves fastest; open tickets have blank resolution time; CSAT is blank when unrated. Teams are named by function (Tier 1, Billing team...), not invented people.
- [x] `tests/test_samples.py`: 8 tests: shapes, demo limits, reproducibility, and each story really present in the data. Full suite: 9 passed.

## Step 1: scaffold (2026-11-27) ✓
- [x] `git init` (branch `main`, no commits). `.gitignore` covers `.env`, venvs, node_modules, dist. `.env.example` lists every setting.
- [x] Deleted previews A and B; `design-previews/c-editorial.html` stays as the style reference.
- [x] Back end: uv project (Python 3.12), FastAPI, pandas, openpyxl, slowapi, openai/groq/anthropic SDKs. `app/config.py` reads `.env`; `app/main.py` serves `/api/health` and the built React app.
- [x] Front end: Vite + React 19 + TypeScript 7, ECharts 6, TanStack Query, self-hosted Newsreader / IBM Plex fonts, Vitest. The Vite demo files and logo were removed. The dev server proxies `/api` to port 8000 and reads `VITE_*` from the root `.env`.
- [x] Tests: `pytest` 1 passed (health). `npm run build` passed. Uvicorn serving `dist/`: `/api/health` ok, `/` and deep links return the app, and a `../` traversal attempt just gets `index.html`.
- Note: the template ships React 19, not the 18 in the plan. Kept: it's current and every library here supports it.
- Note: the `docker compose` plugin isn't installed on this machine (`docker` 28.2 is). Needed in step 15.
- Note: port 8765 is used by another service on this machine; dev runs use 8000 (API) and 5173 (Vite).

## Plan v3: AI-planned dashboard (2026-11-27)
- [x] Your call: an AI decides which charts to show and how large; you suggested tool calls and a grid of boxes. Agreed with one change: it picks from a fixed block catalogue on a 12-column grid with set sizes, and code validates every spec.
- [x] Model: DeepSeek Flash (`deepseek-flash`, currently V4.1 Flash) for the planner, per your choice. It also writes the summary by default, so one key runs the demo. OpenAI-compatible API, JSON mode.
- [x] "Ask for a different view" box added, with safety rules and limits.
- [x] A rules planner (no AI) stays as the fallback; the 3 samples get pre-made plans.
- [x] Privacy line updated: column names and totals go to the AI; rows never do.
- [x] Build steps grew from 14 to 16 (block catalogue, planner, AI layer).
- [x] You approved the plan ("make the project start working").

## Step 0b: preview C, editorial direction (2026-11-27, in progress)
- [x] Studied nomadgroup.io (screenshots at 1440 px and 390 px, plus computed styles). What we take from it: dark sections alternating with warm paper, light serif display type with italic emphasis, small mono data labels, square corners, hairline rules, one yellow-green accent.
- [x] What we don't copy (so it isn't a clone): their layout, map art, logo bar, testimonials and fonts Geist/Geist Mono (we use IBM Plex Sans/Mono instead; Newsreader stays for display).
- [x] New palette validated on paper `#f4f2ec` (blue, olive, plum, terracotta: every check passes). Text colours checked for AA contrast on both paper and ink.
- [x] `design-previews/c-editorial.html`: figures computed live from an embedded, seeded synthetic sample instead of `[x]` placeholders, with working filters, chart hover and the "How this was calculated" dialog.
- [x] Clicked through in Playwright at 1440 px and 375 px: no overflow, no console errors. Region filter updates the KPIs, charts, table and summary. Date range works and swaps if From is after To. Clear filters turns off once nothing is filtered. Trend tooltip works on hover and with the arrow keys. The dialog opens, closes with Escape and returns focus to its button.
- [x] Fixed after review: the trend axis now fits the data (it was 0 to 300k, which made the line look flat), and the hero's "Dec" label moved into the caption so it no longer collides with the line.
- [x] You approved C ("Perfect!"). Pattern decisions recorded as shown in C: uppercase mono labels kept for data labels only; no arrows on buttons.
- [x] PLAN.md rewritten: API table, design tokens, type, components, states, accessibility, build steps updated for C.
- [ ] Your review of PLAN.md

---

## Step 0: plan + style previews (2026-11-27)
- [x] Antislop mode set to DURING (your choice this session).
- [x] Chart palettes for both styles run through the colour-blind/contrast validator: all checks pass (A on paper `#fbf9f4`; B on white and on dark `#171a21`).
- [x] PLAN.md written: architecture, folders, libraries, rules, build steps.
- [x] Preview A: `design-previews/a-financial-report.html`
- [x] Preview B: `design-previews/b-product-dashboard.html`
- [ ] Your approval of the plan
- [ ] Your style pick

- [x] Both previews rendered with Playwright at 1280 px and 375 px (B in light and dark): no horizontal overflow, no console errors. Fixed: A's KPI placeholder size, and A's sample buttons now stack on phones.

Notes:
- In the previews, chart labels shrink on phones because they are scaled SVG. The real app uses ECharts at true pixel size, so this won't carry over.
- Figures in both previews are placeholders and labelled that way on the page. The real figures will come from the sample datasets in step 2.
- Buttons in the previews are not wired (the banner on each page says so). Only B's theme toggle works, because that toggle is part of what you're choosing.
