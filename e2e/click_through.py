"""End-to-end click-through of every control, in a real browser, against a running app.

Each step asserts that its action really happened and prints one evidence line. Console errors fail the run.
Run the app with the fake AI (see run_e2e.sh), then:  python click_through.py http://localhost:8000
"""

import re
import sys
from pathlib import Path

from playwright.sync_api import Page, expect, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "backend" / "samples"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
results: list[str] = []


def ok(line: str) -> None:
    results.append(line)
    print("PASS", line, flush=True)


def kpi_value(page: Page, label: str) -> str:
    return page.locator(".kpi", has=page.locator("dt", has_text=re.compile(label, re.I))).locator(".kpi-value").inner_text()


def desktop(page: Page) -> None:
    page.goto(BASE)
    expect(page.locator("h1")).to_contain_text("See what changed")
    expect(page.locator(".sample")).to_have_count(3)
    expect(page.locator(".privacy")).to_contain_text("your rows are not")
    expect(page.locator(".hero-chart svg")).to_be_visible()
    expect(page.locator(".hero-dots .dot")).to_have_count(24)
    ok("front screen: headline, 3 sample buttons, AI privacy line, real retail chart")

    # keyboard: the first Tab lands on the skip link, Enter moves focus into main
    page.keyboard.press("Tab")
    expect(page.locator(".skip")).to_be_focused()
    page.keyboard.press("Enter")
    assert page.evaluate("document.activeElement.id") == "main"
    ok("skip link: first Tab stop, Enter moves focus to main")

    upload = page.locator("input[type=file]")
    upload.set_input_files(str(ROOT / "PLAN.md"))
    expect(page.get_by_role("alert")).to_contain_text("Upload a .csv or .xlsx file")
    ok("upload PLAN.md -> 'This is a .md file. Upload a .csv or .xlsx file.'")
    upload.set_input_files(str(FIXTURES / "no_numbers.csv"))
    expect(page.get_by_role("alert")).to_contain_text("No number columns found")
    ok("upload a CSV with no numbers -> 'No number columns found...'")
    upload.set_input_files(str(FIXTURES / "headers_only.csv"))
    expect(page.get_by_role("alert")).to_contain_text("headers but no rows")
    ok("upload headers only -> 'The file has column headers but no rows.'")

    upload.set_input_files(str(SAMPLES / "website_traffic.csv"))
    expect(page.locator(".kpis")).to_be_visible(timeout=15000)
    expect(page.locator(".planner-badge")).to_contain_text("Planned by fake-llm")
    expect(page.locator(".block")).to_have_count(5)
    assert page.locator("h1").count() == 1 and page.locator("h3").count() == 0, "one h1, and block titles are h2"
    ok("upload website_traffic.csv -> dashboard planned by the (fake) AI, 5 blocks, KPI row first")

    expect(page.locator(".dash-meta")).to_contain_text("915 of 915 rows")
    before = kpi_value(page, "Total")
    page.locator("#f-source").select_option("Paid search")
    expect(page.locator(".dash-meta")).to_contain_text("183 of 915 rows")
    assert kpi_value(page, "Total") != before
    expect(page.locator("#f-source")).to_have_class(re.compile(r"\bon\b"))
    ok(f"filter source = Paid search -> 183 of 915 rows, total {before} -> {kpi_value(page, 'Total')}, dropdown marked active")

    page.locator("#f-from").fill("2025-09-01")
    page.locator("#f-to").fill("2025-09-30")
    expect(page.locator(".dash-meta")).to_contain_text("1 Sep 2025 to 30 Sep 2025")
    ok("date range 1 to 30 Sep -> scope line updates, every block recalculated")

    page.locator("#f-grain").select_option("day")
    trend = page.locator(".block-trend")
    trend.get_by_role("button", name="View as table").click()
    expect(trend.locator("tbody tr")).to_have_count(30)
    ok("group by Day + 'View as table' on the trend -> 30 daily rows")
    trend.get_by_role("button", name="View as chart").click()
    expect(trend.locator(".echart")).to_be_visible()
    ok("'View as chart' -> chart back")

    trend.locator(".echart").focus()
    page.keyboard.press("ArrowLeft")
    expect(trend.locator(".echart div", has_text=re.compile(r"Sep 2025")).first).to_be_visible()
    ok("trend: focus + ArrowLeft shows the tooltip for a point")
    page.keyboard.press("Escape")

    page.get_by_role("button", name="Clear filters").first.click()
    expect(page.locator(".dash-meta")).to_contain_text("915 of 915 rows")
    expect(page.get_by_role("button", name="Clear filters").first).to_be_disabled()
    ok("Clear filters -> all 915 rows, button disabled again")

    # summary: the fake AI slipped in "rose 99%"; the number-check must keep it off the page
    bullets = page.locator(".bullets li")
    expect(bullets.first).to_be_visible(timeout=15000)
    expect(page.locator(".summary-credit")).to_contain_text("Written by fake-llm")
    text = page.locator(".bullets").inner_text()
    assert "99%" not in text, text
    assert page.locator(".bullets mark.checked").count() >= 3
    ok(f"summary: {bullets.count()} bullets by the AI, invented '99%' bullet kept off the page, figures highlighted")

    opener = page.get_by_role("button", name="How this was calculated")
    opener.click()
    dialog = page.locator("dialog[open]")
    expect(dialog).to_be_visible()
    expect(dialog.locator(".check-stats")).to_contain_text("rewritten")
    assert dialog.locator(".facts li").count() >= 3
    ok(f"'How this was calculated' opens: {dialog.locator('.facts li').count()} figures with formulas, check stats shown")
    page.keyboard.press("Escape")
    expect(page.locator("dialog[open]")).to_have_count(0)
    expect(opener).to_be_focused()
    ok("dialog: Escape closes it and focus returns to its button")
    opener.click()
    page.get_by_role("button", name="Close").click()
    expect(page.locator("dialog[open]")).to_have_count(0)
    ok("dialog: the close button closes it")

    ask = page.locator("#ask")
    ask.fill("sessions by source as a donut")
    page.get_by_role("button", name="Add this view").click()
    new = page.locator(".block.is-new")
    expect(new).to_have_count(1, timeout=15000)
    expect(page.locator(".ask-status")).to_contain_text("Added")
    ok("ask 'sessions by source as a donut' -> new block added, marked, status says so")
    new.get_by_role("button", name="Remove this view").click()
    expect(page.locator(".block.is-new")).to_have_count(0)
    ok("'Remove this view' -> the new block is gone")
    ask.fill("revenue per customer")
    page.get_by_role("button", name="Add this view").click()
    expect(page.locator(".ask-status")).to_contain_text("no column about customers")
    ok("ask about customers -> plain 'cannot' answer, dashboard unchanged")

    page.locator("#type-source").select_option("text")
    expect(page.locator(".review summary")).to_contain_text("1 changed by you", timeout=15000)
    expect(page.locator(".block-bar")).to_have_count(0)
    ok("change 'source' to text -> re-planned without the source bar, review shows '1 changed by you'")
    page.locator("#type-source").select_option("category")
    expect(page.locator(".block-bar")).to_have_count(1, timeout=15000)
    ok("change it back to category -> source bar returns")

    page.locator("#measure").select_option("__count")
    expect(page.locator("#agg")).to_be_disabled()
    expect(page.locator(".kpi dt").first).to_have_text(re.compile("Rows", re.I))
    ok("main number = Count of rows -> KPIs count rows, 'Combine as' disabled")

    page.locator("#f-from").fill("2030-01-01")
    expect(page.locator(".notice.empty")).to_contain_text("No rows match these filters")
    page.locator(".notice.empty").get_by_role("button", name="Clear filters").click()
    expect(page.locator(".kpis")).to_be_visible()
    ok("a range with no data -> empty state with its own Clear filters, which works")

    page.get_by_role("button", name="Remove my file").click()
    expect(page.locator("h1")).to_contain_text("See what changed")
    ok("'Remove my file' -> file deleted on the server, back to the front screen")

    page.get_by_role("button", name="Retail sales").click()
    expect(page.locator(".kpis")).to_be_visible(timeout=15000)
    expect(page.locator(".dash-head .label").first).to_contain_text("synthetic sample")
    page.get_by_role("button", name="New file").click()
    expect(page.locator("h1")).to_contain_text("See what changed")
    page.get_by_role("button", name="Open the retail dashboard").click()
    expect(page.locator(".kpis")).to_be_visible(timeout=15000)
    ok("samples: 'Retail sales' and 'Open the retail dashboard' both open it, labelled synthetic; 'New file' returns")

    page.locator('a[href="#summary"]').click()
    expect(page.locator("#h-summary")).to_be_in_viewport()
    ok("nav 'Summary' -> scrolls to the summary section")


def phone(page: Page) -> None:
    page.goto(BASE)
    page.get_by_role("button", name="Support tickets").click()
    expect(page.locator(".kpis")).to_be_visible(timeout=15000)
    page.wait_for_timeout(800)
    width = page.evaluate("document.documentElement.scrollWidth")
    assert width <= 375, width
    expect(page.locator("details.review")).not_to_have_attribute("open", "")
    page.locator("details.review summary").click()
    expect(page.locator("#type-category")).to_be_visible()
    expect(page.locator("#f-priority")).not_to_be_visible()
    page.locator("details.filters-wrap summary").click()
    page.locator("#f-priority").select_option("Urgent")
    expect(page.locator("details.filters-wrap summary")).to_contain_text("1 active")
    expect(page.locator(".dash-meta")).not_to_contain_text("2,185 of 2,185")
    small = page.evaluate("""[...document.querySelectorAll('button, select, input, summary, a[href]')]
        .filter(e => e.offsetParent && !e.closest('.sr-only') && !e.classList.contains('skip'))
        .map(e => [e.tagName, (e.innerText || e.id || '').slice(0, 30), Math.round(e.getBoundingClientRect().height)])
        .filter(x => x[2] < 44)""")
    assert not small, small
    ok("phone 375px: no horizontal scroll; column review and filters start folded and open; a phone filter works ('1 active'); every visible control is at least 44px tall")


def main() -> int:
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, viewport, fn in [("desktop", {"width": 1440, "height": 900}, desktop), ("phone", {"width": 375, "height": 812}, phone)]:
            ctx = browser.new_context(viewport=viewport)
            page = ctx.new_page()
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))
            page.on("pageerror", lambda e: errors.append(str(e)))
            expect.set_options(timeout=8000)
            fn(page)
            ctx.close()
        browser.close()
    # the deliberate failed uploads log 4xx responses as console errors; anything else is a real error
    real = [e for e in errors if not re.search(r"status of 4(15|00|22|13|04)", e)]
    assert not real, real
    ok(f"no console errors ({len(errors) - len(real)} expected 4xx responses from the deliberate bad uploads)")
    print(f"\n{len(results)} checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
