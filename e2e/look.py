"""Quick visual pass: screenshots of the front screen and a sample dashboard, plus console errors."""
import asyncio, sys
from playwright.async_api import async_playwright

BASE, OUT = sys.argv[1], sys.argv[2]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for label, vp in [("desk", {"width": 1440, "height": 900}), ("phone", {"width": 375, "height": 812})]:
            ctx = await b.new_context(viewport=vp)
            pg = await ctx.new_page()
            errs = []
            pg.on("console", lambda m: m.type == "error" and errs.append(m.text))
            pg.on("pageerror", lambda e: errs.append(str(e)))
            await pg.goto(BASE); await pg.wait_for_timeout(1500)
            await pg.screenshot(path=f"{OUT}/app-{label}-front.png", full_page=True)
            await pg.get_by_role("button", name="Retail sales").click()
            await pg.wait_for_selector(".kpis", timeout=15000); await pg.wait_for_timeout(2500)
            await pg.screenshot(path=f"{OUT}/app-{label}-dash.png", full_page=True)
            sw = await pg.evaluate("document.documentElement.scrollWidth")
            print(label, "scrollWidth", sw, "errors", errs)
            await ctx.close()
        await b.close()

asyncio.run(main())
