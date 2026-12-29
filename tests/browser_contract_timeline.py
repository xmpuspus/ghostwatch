"""Browser journey against a locally served production export."""

import argparse
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import TimeoutError as BrowserTimeout
from playwright.sync_api import expect, sync_playwright

CAPALANGAN = re.compile("CAPALANGAN", re.I)
JULY_22 = re.compile("Carina radar pass.*Jul 22, 2024")
JULY_30_URL = re.compile("at=flood-2024-07-30$")
CARINA_ROUTE = "**/data/timeline/carina.geojson"


def check_geojson_download(page):
    """Use the inline response headers from the public host."""

    def inline_geojson(route):
        response = route.fetch()
        route.fulfill(
            response=response,
            headers={
                **response.headers,
                "content-type": "application/geo+json",
                "content-disposition": 'inline; filename="carina.geojson"',
            },
        )

    page.context.route(CARINA_ROUTE, inline_geojson)
    original_url = page.url
    try:
        with page.expect_download(timeout=5000) as downloaded:
            page.get_by_role("link", name="Download Carina GeoJSON").click()
        download = downloaded.value
        assert download.suggested_filename == "carina.geojson"
        source = Path(__file__).resolve().parents[1] / "web/public/data/timeline/carina.geojson"
        assert download.path().read_bytes() == source.read_bytes()
        assert page.url == original_url
        assert len(page.context.pages) == 1
    finally:
        page.context.unroute(CARINA_ROUTE, inline_geojson)


def wait_for_tiles(page):
    try:
        page.wait_for_function(
            """[".leaflet-tile-pane", ".leaflet-wbAfter-pane"].every((selector) => {
                const tiles = [...document.querySelectorAll(
                    ".ct-imagery " + selector + " img.leaflet-tile"
                )];
                return tiles.length && tiles.every((tile) => tile.complete)
                    && tiles.some((tile) => tile.naturalWidth > 0);
            })""",
            timeout=12000,
        )
    except BrowserTimeout:
        # Screenshot the explicit provider status when the external service is unavailable.
        expect(page.locator(".ct-imagery").get_by_role("status").first).to_be_visible()


def check_wayback(browser, base, output):
    address = f"{base}/timeline/?id=19CG0158&at=historical"
    context = browser.new_context(viewport={"width": 1440, "height": 960}, reduced_motion="reduce")
    page = context.new_page()
    page.goto(address, wait_until="domcontentloaded")
    older = page.get_by_role("combobox", name="Older")
    newer = page.get_by_role("combobox", name="Newer")
    expect(older).to_be_visible()
    frame = page.get_by_role("region", name="Historical imagery map")
    tile = frame.locator(".leaflet-tile").first
    expect(tile).to_have_css("position", "absolute")
    expect(frame).to_have_css("overflow", "hidden")
    wait_for_tiles(page)
    page.screenshot(path=output / "05-wayback-desktop-cold.png")

    slider = page.get_by_role("slider")
    slider.press("ArrowLeft")
    expect(slider).to_have_attribute("aria-valuenow", "47")
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_role("button", name="Zoom out")).to_be_focused()
    page.keyboard.press("Shift+Tab")
    expect(page.get_by_role("button", name="Zoom in")).to_be_focused()

    earlier = older.locator("option").first.get_attribute("value")
    later = older.locator("option").nth(1).get_attribute("value")
    older.select_option(later)
    expect(newer.locator(f'option[value="{earlier}"]')).to_have_count(0)
    for query in (f"before={later}&after={earlier}", f"before=missing&after={earlier}"):
        page.goto(f"{address}&{query}", wait_until="domcontentloaded")
        expect(
            page.get_by_text("The shared dates are unavailable or out of order.", exact=False)
        ).to_be_visible()
        selected = parse_qs(urlsplit(page.url).query)
        assert selected.get("before") == [older.input_value()]
        assert selected.get("after") == [newer.input_value()]
        assert (
            older.locator("option:checked").inner_text()
            <= newer.locator("option:checked").inner_text()
        )

    phone = browser.new_context(
        viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True
    )
    mobile = phone.new_page()
    mobile.goto(address, wait_until="domcontentloaded")
    mobile.get_by_role("radio", name="TL").click()
    mobile.reload(wait_until="domcontentloaded")
    expect(mobile.locator("html")).to_have_attribute("lang", "fil")
    expect(mobile.get_by_role("heading", level=1)).to_have_text("Kasaysayan ng Imprastraktura")
    expect(mobile.get_by_role("combobox", name="Mas luma")).to_be_visible()
    expect(mobile.get_by_role("button", name="Palakihin")).to_be_visible()
    assert mobile.evaluate("document.documentElement.scrollWidth === window.innerWidth")
    mobile.set_viewport_size({"width": 320, "height": 844})
    labels = mobile.locator(".ct-imagery .coord.absolute").all()
    assert len(labels) == 2
    first, second = [label.bounding_box() for label in labels]
    assert first and second and first["x"] + first["width"] <= second["x"]
    mobile.set_viewport_size({"width": 390, "height": 844})
    wait_for_tiles(mobile)
    mobile.screenshot(path=output / "06-wayback-filipino-phone.png", full_page=True)

    observed = []
    mobile.route(
        "https://wayback.maptiles.arcgis.com/**",
        lambda route: (observed.append(route.request.url), route.abort()),
    )
    mobile.reload(wait_until="domcontentloaded")
    retry = mobile.get_by_role("button", name="Subukang buksan muli ang mga larawan")
    expect(retry).to_be_visible()
    assert observed
    mobile.screenshot(path=output / "07-wayback-outage-phone.png", full_page=True)
    count = len(observed)
    retry.click()
    expect(retry).to_be_visible()
    assert len(observed) > count, observed
    context.close()
    phone.close()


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
        fonts = page.evaluate(
            """async () => {
                const expected = [
                    ['700 16px "Archivo Variable"', 'Contract timeline'],
                    ['400 16px "Hanken Grotesk Variable"', 'Pagbaha'],
                    ['400 16px "IBM Plex Mono"', '₱19CG0158'],
                ];
                const faces = await Promise.all(expected.map(([font, sample]) =>
                    document.fonts.load(font, sample)
                ));
                const assets = performance.getEntriesByType('resource')
                    .map((entry) => new URL(entry.name))
                    .filter((url) => url.pathname.endsWith('.woff2'));
                return {
                    loaded: faces.every((group) => group.length &&
                        group.every((face) => face.status === 'loaded')),
                    local: assets.length >= 3 &&
                        assets.every((url) => url.origin === location.origin),
                };
            }"""
        )
        assert fonts == {"loaded": True, "local": True}, fonts
        page.screenshot(path=args.output / "01-contract-desktop.png")

        nav = page.get_by_role("navigation", name="Contract timeline")
        nav.get_by_role("button", name=JULY_22).click()
        expect(page.get_by_text("Nearest detected water: 122 m", exact=False)).to_be_visible()
        expect(page.get_by_role("status", name="Loading dated flood shapes…")).to_have_count(0)
        expect(page.locator(".ct-radar canvas").first).to_be_visible()
        expect(page.get_by_text("Loading satellite basemap…", exact=True)).to_have_count(0)
        check_geojson_download(page)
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
        check_wayback(browser, args.base, args.output)
        browser.close()
        print("Map search, date links, browser history and phone layout passed")
        print("Imagery, budget records, evidence coverage and invalid IDs passed")
        print("Cold Wayback CSS, dates, offline tiles, keyboard and Filipino persistence passed")


if __name__ == "__main__":
    main()
