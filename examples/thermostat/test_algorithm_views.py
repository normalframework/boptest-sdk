"""Read-only algorithm viewer browser checks; no BOPTEST service is contacted."""
import json
from pathlib import Path
import threading
import unittest
from http.server import ThreadingHTTPServer

from playwright.async_api import async_playwright
from test_ui_faults import QuietStaticHandler

ROOT = Path(__file__).resolve().parent


class AlgorithmViewsTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietStaticHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    async def test_source_tabs_native_diagram_and_mobile_layout_without_api_calls(self):
        sources = json.loads((ROOT / "algorithm-assets/sources.json").read_text(encoding="utf-8"))
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page(viewport={"width": 1280, "height": 1000}, color_scheme="light")
            calls, errors = [], []
            page.on("request", lambda req: calls.append(req.url) if "/boptest/" in req.url else None)
            page.on("pageerror", lambda error: errors.append(str(error)))
            await page.goto(f"http://127.0.0.1:{self.server.server_port}/algorithms.html")
            await page.locator("#modelicaSources pre").first.wait_for(state="attached")
            self.assertEqual(await page.locator("#modelicaSources pre").first.text_content(), sources["SingleZoneLab.mo"])
            await page.get_by_role("tab", name="G36 CDL", exact=True).click()
            self.assertFalse(await page.locator("#view-g36").is_hidden())
            await page.wait_for_function("document.querySelector('#nativeImage').naturalWidth > 0")
            self.assertTrue(await page.locator(".about").evaluate("node => !node.open"))
            self.assertNotIn("SHA-256", await page.locator("body").inner_text())
            self.assertEqual(await page.locator("#g36Sources pre").text_content(), sources["Buildings.Controls.OBC.ASHRAE.G36.ThermalZones.ControlLoops.mo"])
            evidence = ROOT / "evidence"
            evidence.mkdir(exist_ok=True)
            await page.screenshot(path=str(evidence / "algorithm-g36.png"), full_page=True)
            await page.get_by_role("tab", name="Plain thermostat", exact=True).click()
            self.assertEqual(await page.locator("#plainSources pre").first.text_content(), sources["ThermostatHysteresis.mo"])
            await page.locator("#plainSources summary").first.click()
            await page.screenshot(path=str(evidence / "algorithm-plain.png"), full_page=True)
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.get_by_role("tab", name="G36 CDL", exact=True).click()
            self.assertTrue(await page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
            await page.screenshot(path=str(evidence / "algorithm-mobile.png"), full_page=True)
            self.assertEqual(calls, [])
            self.assertEqual(errors, [])
            await browser.close()

    async def test_missing_source_is_reported(self):
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            page = await browser.new_page()
            await page.route("**/algorithm-assets/sources.json", lambda route: route.fulfill(status=404, body="missing"))
            await page.goto(f"http://127.0.0.1:{self.server.server_port}/algorithms.html")
            await page.get_by_text("Could not load algorithm sources:", exact=False).wait_for()
            self.assertIn("fault", await page.locator("#loadStatus").get_attribute("class"))
            await browser.close()
