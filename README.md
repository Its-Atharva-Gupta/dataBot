# dataBot

Upload a spreadsheet, get an instant dashboard, and read a short summary in which every figure has been checked.

![Front screen](docs/screenshots/1-front.png)

## What it does

1. **Takes a file.** Upload a CSV or Excel (.xlsx) file, drop it on the page, or open one of three synthetic samples: retail sales by region and month, website traffic by day, or support tickets by category and status.
2. **Reads the columns.** Each column is detected as a date, number, category or text, with example values and the reason for the choice. Any type can be corrected, and you can pick the main number and whether to add it up or average it.
3. **Plans the dashboard.** An AI planner (DeepSeek Flash by default) looks at a profile of the columns and picks charts from a fixed menu: KPI row, trend, bar (top 10 + Other), stacked breakdown, histogram, donut, heatmap, scatter, top and bottom performers, table. Code checks every choice: a donut with too many slices becomes a bar, an impossible chart is dropped, and the order is always KPIs, then the trend, then breakdowns. Without an AI key, a rules planner builds the dashboard instead.
4. **Filters.** A date range, category dropdowns and the period size (day, week, month...) update every block.
5. **Takes requests.** "Ask for a different view" turns a plain request ("sessions by source as a donut") into a new block, or answers plainly when the file can't support it.
6. **Summarises.** 3 to 5 plain-English bullets, such as "Sales fell 10.0% in Mar 2025 vs Feb 2025, down 14,686" and "North drove the drop, down 16,667 or 51.0%". What moved the headline change is worked out for the plan's main categories, whatever charts are on the page. Every figure is highlighted, and "How this was calculated" lists each one with its formula.

## How the numbers stay right

The accuracy rule is built into the code, not left to the prompt.

- **Code calculates every number** with pandas: KPIs, period-over-period change, top 10 + Other, shares and the rest.
- **The AI never sees your rows.** The planner gets a profile of the columns (names, types, counts, ranges, most common category values). The summary model gets only the calculated figures, each with an id.
- **Every figure in the summary is checked** against those calculated values (`backend/app/summary/numcheck.py`):
  - a number must equal a figure rounded to the precision it is written at: 12.3% passes as "12%", "15%" fails
  - percentages only match percentages
  - "fell" or "rose" must agree with the sign
  - month and category names must belong to the figure: "mostly in the West" fails when the figure is about the North
  - a bullet must contain at least one checked figure
- **A failed bullet is rewritten once, then dropped.** If fewer than 3 survive, template sentences written from the same figures fill the gap. The page says who wrote the summary: the AI, or the template and why.
- Chart titles never contain digits, so no unchecked number can reach the page through a title.

![Summary with checked figures](docs/screenshots/4-summary.png)
![How this was calculated](docs/screenshots/5-how-this-was-calculated.png)

## Run it with Docker

```bash
cp .env.example .env        # then set DEEPSEEK_API_KEY
docker compose up -d --build    # or: docker-compose up -d --build
```

Open http://localhost:8000. It also starts without a `.env`. In that case the rules planner and the template summary run, and the page says so.

- **One process:** the image serves the API and the built front end on port 8000.
- **Hardened:** it runs as a non-root user on a read-only filesystem, with a 1 GB memory cap.
- **One worker, on purpose:** uploaded files live in that process's memory.
- **Behind a reverse proxy** (nginx, Caddy), set `TRUST_PROXY=true` so the rate limits see each visitor's real address.

## Run it for development

```bash
# back end (Python 3.12, uv)
cd backend && uv sync && uv run uvicorn app.main:app --reload --port 8000

# front end (Node 22), in another terminal; proxies /api to :8000
cd frontend && npm install && npm run dev
```

Then open http://localhost:5173.

## Configuration (`.env`)

| Setting | Default | What it does |
|---|---|---|
| `PLANNER_PROVIDER` | `deepseek` | `deepseek`, `openai_compatible` or `rules` (no AI) |
| `PLANNER_MODEL` | `deepseek-flash` | Model for planning and "Ask for a different view" |
| `SUMMARY_PROVIDER` | `deepseek` | `deepseek`, `groq`, `anthropic` (Claude Haiku 5.5) or `template` (no AI) |
| `SUMMARY_MODEL` | `deepseek-flash` | e.g. `claude-haiku-5-5` with `anthropic`, or a Groq model name |
| `DEEPSEEK_API_KEY`, `GROQ_API_KEY`, `ANTHROPIC_API_KEY` | empty | Only the ones for the providers you use |
| `OPENAI_COMPATIBLE_API_KEY`, `OPENAI_COMPATIBLE_BASE_URL` | empty | For `PLANNER_PROVIDER=openai_compatible` |
| `PLANNER_TIMEOUT_SECONDS` | `15` | After this, the rules planner takes over |
| `PLANNER_THINKING`, `SUMMARY_THINKING` | `low`, `off` | DeepSeek only: how long the model thinks first (`off`, `low`, `high`, `max`). Measured: planning at `low` takes about 5 s, the summary with thinking `off` about 1.5 s |
| `MAX_UPLOAD_MB`, `MAX_ROWS` | `10`, `50000` | Upload limits |
| `DATASET_TTL_MINUTES` | `60` | A file is deleted this long after its last use |
| `AI_DAILY_CAP` | `500` | AI calls per day across all visitors; past it, rules and template take over |
| `TRUST_PROXY` | `false` | Read visitor IPs from `X-Forwarded-For` (only behind your own proxy) |

**Pre-planned samples.** With a key set, `cd backend && uv run python scripts/plan_samples.py` asks the AI to plan each sample once and saves the plans in `backend/samples/plans/`. The samples then open instantly and look the same every time. Review the printed plans before committing them.

## Limits and privacy

- **Limits:** CSV or .xlsx, up to 10 MB and 50,000 rows. Each rejection says exactly what's wrong: "This is a .pdf file. Upload a .csv or .xlsx file.", "The file has column headers but no rows.", "No number columns found...", "This file has 62,140 rows. The demo handles up to 50,000."
- **Memory only:** files are parsed in memory and never written to a database or logged. Large uploads may pass through the container's in-memory `/tmp` during the request. A file is deleted 60 minutes after its last use, and "Remove my file" deletes it at once.
- **What reaches the AI provider:** column names, types and summary statistics (to plan), and calculated figures (to summarise). Never rows. The front screen says this.
- **Rate limits per visitor:** uploads 10/min, dashboard updates 120/min, plans 10/min, new views 10/min, summaries 12/min. On top of that there are daily AI caps per visitor and overall.

## Tests

```bash
cd backend && uv run pytest          # 290 tests
cd frontend && npm test              # 19 tests
./e2e/run_e2e.sh                     # 28-step browser click-through (needs uv; fetches Playwright)
./e2e/run_e2e_docker.sh              # the same against the Docker image
```

- **Back-end tests:** column detection, KPI maths, period-over-period change (normal, partial, zero or missing previous period), every chart block, the validator and layout, the AI planner and ask box (with a fake model), the number-check on the summary, and the API end to end.
- **Browser tests:** these run against a local fake OpenAI-compatible server (`e2e/fake_llm.py`), so the real AI client code runs without a key. On purpose, the fake writes one summary bullet with an invented figure, and the test checks that it never reaches the page.

## Screenshots

These were taken with DeepSeek Flash planning the dashboard and writing the summary. Without a key, the badge reads "Planned by rules" and the template writes the summary; the figures are the same either way, because code calculates them. Retake with `uv run --with playwright python e2e/screenshots.py http://localhost:8000`.

| | |
|---|---|
| ![Dashboard](docs/screenshots/2-dashboard.png) | ![Filtered to Q1 2025](docs/screenshots/3-filtered-q1-2025.png) |
| Retail sample, all dates | Filtered to Jan to Mar 2025: sales down 10.0% in March |

<img src="docs/screenshots/6-phone.png" alt="Support tickets dashboard on a phone" width="300">

## Project layout

```
backend/app/
  ingest.py, detect.py, profile.py     file reading, column types, the profile the planner sees
  analysis/                            periods, filters, measures, facts, number formatting
  blocks/                              one module per chart block + the catalogue
  planning/                            spec, validator, 12-column layout, rules planner, AI planner
  summary/                             number-check and the summary service
  ai/                                  provider clients, daily budget
  api.py, store.py, limits.py, main.py
backend/samples/                       3 synthetic datasets (scripts/make_samples.py regenerates them)
frontend/src/                          React + TypeScript, ECharts, design tokens
e2e/                                   browser click-through, fake AI server, screenshot script
```

See [PLAN.md](PLAN.md) for the design and [DEMO_SCRIPT.md](DEMO_SCRIPT.md) for the 60-second demo.

The sample data is synthetic and generated by a seeded script. Demo only: check important figures against your source data.
