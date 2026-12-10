"""Run the static dashboard in Chromium with a temporary local HTTP server."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from threading import Thread
import unittest
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright

DASHBOARD = Path(__file__).resolve().parents[2] / "dashboard"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass


class DashboardBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        handler = partial(QuietHandler, directory=str(DASHBOARD))
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        cls.addClassCleanup(server.server_close)
        Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.url = f"http://127.0.0.1:{server.server_port}/"

        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch(
            executable_path=os.environ.get("PLAYWRIGHT_CHROMIUM_EXECUTABLE")
        )
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(viewport={"width": 1440, "height": 1000})
        self.addCleanup(self.page.close)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def tearDown(self):
        self.assertEqual(self.errors, [], "The page raised an unhandled JavaScript error")

    def load(self, query=""):
        self.page.goto(self.url + query)
        expect(self.page.locator("#dashboard")).to_be_visible()

    def test_replay_metrics_filters_and_chart(self):
        self.load()
        page = self.page
        expect(page.locator("#station option")).to_have_count(10)
        expect(page.locator("#scored-count")).to_have_text("7,420")
        expect(page.locator("#boosted-mae")).to_have_text("4.94")
        expect(page.locator("#weekly-mae")).to_have_text("7.84")
        expect(page.locator("#overall-coverage")).to_have_text("91.0%")
        expect(page.locator("#overall-width")).to_have_text("19.76 trips mean width")
        chart = page.locator("#chart")
        self.assertTrue(chart.evaluate("""
            canvas => {
                const pixels = canvas.getContext('2d').getImageData(0, 0, canvas.width, canvas.height);
                return pixels.data.some(value => value !== 0);
            }
        """), "The chart canvas is blank")

        page.locator("#station").select_option("6912.01")
        expect(chart).to_have_attribute(
            "aria-label", "Hourly departures for 7 Ave & Central Park South on Wednesday, October 15"
        )
        page.locator("#method").select_option("pooled")
        expect(page.locator("#overall-coverage")).to_have_text("91.8%")
        expect(page.locator("#overall-width")).to_have_text("22.64 trips mean width")
        expect(page.locator("#coverage-rows")).to_contain_text("77.2%")
        self.assertEqual(parse_qs(urlparse(page.url).query), {
            "station": ["6912.01"], "date": ["2025-10-15"], "interval": ["pooled"],
        })

        page.locator("#weekly-toggle").check()
        expect(page.locator("#weekly-legend")).to_be_visible()
        expect(page.locator("#hour-weekly-row")).to_be_visible()
        chart.press("ArrowRight")
        expect(page.locator("#hour-title")).to_have_text("09:00")
        chart.press("ArrowLeft")
        expect(page.locator("#hour-title")).to_have_text("08:00")
        chart.hover(position={"x": 40, "y": 90})
        expect(page.locator("#hour-title")).to_have_text("00:00")

    def test_missing_source_hours_and_missing_weekly_lags_are_distinct(self):
        self.load("?station=6140.05&date=2025-10-20&interval=pooled")
        page = self.page
        expect(page.locator("#method")).to_have_value("pooled")
        expect(page.locator("#day-scored")).to_have_text("22 / 24")
        expect(page.locator("#gap-legend")).to_be_visible()
        for _ in range(5):
            page.locator("#chart").press("ArrowLeft")
        expect(page.locator("#hour-title")).to_have_text("03:00")
        expect(page.locator("#hour-gap")).to_be_visible()
        expect(page.locator("#hour-values")).to_be_hidden()

        page.get_by_text("Hourly data", exact=True).click()
        expect(page.locator("#hourly-rows tr")).to_have_count(24)
        expect(page.locator(".gap-row th")).to_have_text(["03:00", "04:00"])

        page.locator("#day").fill("2025-10-27")
        expect(page.locator("#day-scored")).to_have_text("24 / 24")
        expect(page.locator(".gap-row")).to_have_count(0)
        page.locator("#weekly-toggle").check()
        expect(page.locator("#hour-weekly")).to_have_text("—")
        expect(page.locator("#hour-values")).to_be_visible()
        expect(page.locator("#hour-gap")).to_be_hidden()

    def test_invalid_shared_filters_and_date_boundaries(self):
        self.load("?station=invalid&date=2025-11-01&interval=invalid")
        page = self.page
        expect(page.locator("#station")).to_have_value("6140.05")
        expect(page.locator("#day")).to_have_value("2025-10-15")
        expect(page.locator("#method")).to_have_value("scaled")

        previous = page.get_by_role("button", name="Previous day")
        next_day = page.get_by_role("button", name="Next day")
        page.locator("#day").fill("2025-10-01")
        expect(previous).to_be_disabled()
        next_day.click()
        expect(page.locator("#day")).to_have_value("2025-10-02")
        page.locator("#day").fill("2025-10-31")
        expect(next_day).to_be_disabled()
        previous.click()
        expect(page.locator("#day")).to_have_value("2025-10-30")

    def test_small_screen_layout_and_touch(self):
        for width in (768, 390, 320):
            with self.subTest(width=width):
                page = self.browser.new_page(
                    viewport={"width": width, "height": 844},
                    is_mobile=width <= 390,
                    has_touch=width <= 390,
                )
                try:
                    page.goto(self.url)
                    expect(page.locator("#dashboard")).to_be_visible()
                    self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                    self.assertGreater(page.locator("#chart").bounding_box()["width"], 200)
                    if width == 390:
                        page.locator("#chart").tap(position={"x": 40, "y": 100})
                        expect(page.locator("#hour-title")).to_have_text("00:00")
                finally:
                    page.close()

    def test_data_request_failure_has_an_error_state(self):
        self.page.route("**/october.json", lambda route: route.fulfill(status=503))
        self.page.goto(self.url)
        expect(self.page.locator("#load-status")).to_contain_text("could not be loaded")
        expect(self.page.locator("#dashboard")).to_be_hidden()
