"""Browser journey against a locally served production export."""

import argparse
import re
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

CAPALANGAN = re.compile("CAPALANGAN", re.I)
JULY_22 = re.compile("Carina radar pass.*Jul 22, 2024")
JULY_30_URL = re.compile("at=flood-2024-07-30$")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("output", type=Path)
    parser.add_argument("--chromium", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as play:
        browser = play.chromium.launch(executable_path=args.chromium)
        context = browser.new_context(
            viewport={"width": 1440, "height": 960},
            reduced_motion="reduce",
            permissions=["clipboard-read", "clipboard-write"],
        )
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))

        page.goto(f"{args.base}/map/", wait_until="domcontentloaded")
        search = page.get_by_role("searchbox", name="Search projects")
        search.fill("19CG0158")
        page.get_by_role("button", name=CAPALANGAN).click()
        page.get_by_role("link", name="Open contract timeline").click()
        expect(page.get_by_role("heading", name="Infrastructure Time Machine")).to_be_visible()
        expect(page.get_by_text("₱18,604,467.68", exact=True)).to_be_visible()
        expect(page.get_by_text("Dec 3, 2019", exact=True).last).to_be_visible()
        page.screenshot(path=args.output / "01-contract-desktop.png")

        nav = page.get_by_role("navigation", name="Contract timeline")
        nav.get_by_role("button", name=JULY_22).click()
        expect(page.get_by_text("Nearest detected water: 122 m", exact=False)).to_be_visible()
        expect(page.get_by_role("status", name="Loading dated flood shapes…")).to_have_count(0)
        expect(page.locator(".ct-radar canvas").first).to_be_visible()
        expect(page.get_by_text("Loading satellite basemap…", exact=True)).to_have_count(0)
        page.get_by_role("button", name="Copy this moment").click()
        expect(page.get_by_text("Link copied", exact=True)).to_be_visible()
        target = page.evaluate("navigator.clipboard.readText()")
        assert target.endswith("/timeline/?id=19CG0158&at=flood-2024-07-22"), target
        page.screenshot(path=args.output / "02-radar-desktop.png")
        page.get_by_role("button", name="Next evidence").click()
        expect(page).to_have_url(JULY_30_URL)
        page.go_back()
        expect(page).to_have_url(target)

        cold = browser.new_page(
            viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
        )
        cold.on("pageerror", lambda error: errors.append(str(error)))
        cold.goto(target, wait_until="domcontentloaded")
        expect(cold.get_by_role("heading", name="Carina radar pass")).to_be_visible()
        expect(cold.get_by_text("Nearest detected water: 122 m", exact=False)).to_be_visible()
        assert cold.evaluate("document.documentElement.scrollWidth === window.innerWidth")
        expect(cold.locator(".ct-radar canvas").first).to_be_visible()
        expect(cold.get_by_text("Loading satellite basemap…", exact=True)).to_have_count(0)
        cold.screenshot(path=args.output / "03-radar-phone.png", full_page=True)
        cold.reload(wait_until="domcontentloaded")
        expect(cold.get_by_text("Nearest detected water: 122 m", exact=False)).to_be_visible()
        cold.route("https://server.arcgisonline.com/**", lambda route: route.abort())
        cold.reload(wait_until="domcontentloaded")
        expect(cold.get_by_text("Satellite basemap unavailable.", exact=False)).to_be_visible()
        expect(cold.locator(".ct-radar canvas").first).to_be_visible()

        page.goto(
            f"{args.base}/timeline/?id=22DN0068&at=composite-before", wait_until="domcontentloaded"
        )
        expect(page.get_by_role("heading", name="Earlier composite")).to_be_visible()
        slider = page.get_by_role("slider")
        expect(slider).to_have_attribute("aria-valuenow", "80")
        slider.focus()
        slider.press("ArrowLeft")
        expect(slider).to_have_attribute("aria-valuenow", "77")
        page.screenshot(path=args.output / "04-composite-desktop.png")
        nav.get_by_role("button", name="Historical basemaps").click()
        older = page.get_by_role("combobox", name="Older")
        expect(older).to_be_visible()
        options = older.locator("option").all()
        assert len(options) > 1
        value = options[1].get_attribute("value")
        older.select_option(value)
        page.reload(wait_until="domcontentloaded")
        expect(older).to_have_value(value)

        page.get_by_role("textbox", name="Contract ID").fill("22dn0068")
        page.get_by_role("button", name="Open contract", exact=True).click()
        expect(page.get_by_text("₱49,000,000.00", exact=True)).to_be_visible()
        expect(page.get_by_text("₱48,946,916.50", exact=True)).to_have_count(2)
        nav.get_by_role("button", name="Inspection and audit coverage").click()
        expect(page.get_by_text("contains no exact contract ID match", exact=False)).to_be_visible()

        page.goto(f"{args.base}/timeline/?id=24BG0258&at=flood", wait_until="domcontentloaded")
        expect(
            page.get_by_text("falls outside the published Carina study area", exact=False)
        ).to_be_visible()
        page.goto(f"{args.base}/timeline/?id=ZZZZ99", wait_until="domcontentloaded")
        expect(page.get_by_text("outside this map snapshot", exact=False)).to_be_visible()
        page.goto(f"{args.base}/timeline/?id=%2F%2E%2E", wait_until="domcontentloaded")
        expect(
            page.get_by_role("alert").filter(has_text="That contract ID could not be read.")
        ).to_be_visible()
        assert not errors, errors
        browser.close()
        print("Map search, date links, browser history and phone layout passed")
        print("Imagery, budget records, evidence coverage and invalid IDs passed")


if __name__ == "__main__":
    main()
