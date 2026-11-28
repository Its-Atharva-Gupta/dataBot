"""Capture the README screenshots from a running app into docs/screenshots/.

Usage (app running on :8000):  uv run --with playwright python e2e/screenshots.py http://localhost:8000
Whatever AI the app is configured with appears in the screenshots ("Planned by ...", "Written by ..."),
so take them with the setup you want to show.
"""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
OUT = Path(__file__).resolve().parents[1] / "docs" / "screenshots"
OUT.mkdir(parents=True, exist_ok=True)


def shot(page, name, **kw):
    page.wait_for_timeout(700)
    page.screenshot(path=str(OUT / name), **kw)
    print("saved", OUT / name)


with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page.goto(BASE)
    page.wait_for_selector(".hero-dots .dot")
    shot(page, "1-front.png")

    page.get_by_role("button", name="Retail sales").click()
    page.wait_for_selector(".kpis")
    page.locator("details.review").evaluate("d => d.open = false")
    page.locator("#dashboard").scroll_into_view_if_needed()
    page.evaluate("window.scrollTo(0, document.getElementById('dashboard').offsetTop)")
    shot(page, "2-dashboard.png")

    page.locator("#f-from").fill("2025-01-01")
    page.locator("#f-to").fill("2025-03-31")
    page.wait_for_function("document.querySelector('.dash-meta').innerText.includes('31 Mar 2025')")
    page.evaluate("window.scrollTo(0, document.querySelector('.filters').offsetTop - 24)")
    shot(page, "3-filtered-q1-2025.png")

    page.wait_for_function("document.querySelector('.summary-scope') && document.querySelector('.summary-scope').textContent.includes('31 Mar 2025')", timeout=20000)
    page.locator("#summary").scroll_into_view_if_needed()
    page.wait_for_timeout(400)
    page.locator("#summary").screenshot(path=str(OUT / "4-summary.png"))
    print("saved", OUT / "4-summary.png")

    page.get_by_role("button", name="How this was calculated").click()
    page.wait_for_selector("dialog[open]")
    shot(page, "5-how-this-was-calculated.png")
    page.keyboard.press("Escape")

    phone = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2)
    phone.goto(BASE)
    phone.get_by_role("button", name="Support tickets").click()
    phone.wait_for_selector(".kpis")
    phone.evaluate("window.scrollTo(0, document.getElementById('dashboard').offsetTop)")
    shot(phone, "6-phone.png")
    b.close()
