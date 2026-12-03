"""Offline browser-client fault tests with an in-process fake BOPTEST response."""
import asyncio
import json
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent
class QuietStaticHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_message(self, *_args):
        pass


class UIClientFaultTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietStaticHandler)
        cls.port = cls.server.server_port
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    async def run_case(self, fault=None, constant_temperature=False, invalid_command=False,
                       metadata_fault=None, reference_out_of_bounds=False,
                       queue_start=False, cancel_start=False, startup_stop_retry=False,
                       release_stop_retry=False, bad_config_unit=False, envelope_status=None,
                       release_fault=None, thermostat_profile=False,
                       fahrenheit_command=False, preference_roundtrip=False,
                       minimal_view=False, auto_run=False, inflight_stop=False,
                       initial_time=0):
        calls = []
        advances = []
        stop_requests = {"count": 0}
        step_size = {"value": 3600}
        model_time = {"value": initial_time}
        advance_entered = asyncio.Event()
        release_blocked_advance = asyncio.Event()
        inflight = {"count": 0, "maximum": 0, "blocked": False}
        async with async_playwright() as playwright:
            browser = await playwright.chromium.launch(headless=True)
            page = await browser.new_page(color_scheme="dark")

            async def fake_boptest(route):
                request = route.request
                parsed = urlsplit(request.url)
                path = parsed.path.removeprefix("/boptest")
                calls.append((request.method, path))
                if path == "/version":
                    data = {"status": 200, "payload": {"version": "0.9.0"}}
                elif path.endswith("/select-async"):
                    data = {"testid": "fake-test-id"}
                elif path == "/status/fake-test-id":
                    data = "Queued" if queue_start else "Running"
                elif path == "/initialize/fake-test-id":
                    data = {"status": 200, "payload": {
                        "time": initial_time,
                        "TZon_y": 293.15,
                        "yHeaApplied_y": 0,
                        "yCooApplied_y": 0,
                        # Inactive external input echoes deliberately differ from the applied
                        # internal setpoints; the UI must use THeaApplied_y / TCooApplied_y.
                        "oveHea_u": 283.15,
                        "oveHea_activate": 0,
                        "oveCoo_u": 288.15,
                        "oveCoo_activate": 0,
                        "THeaApplied_y": 313.15 if reference_out_of_bounds else 293.15,
                        "TCooApplied_y": 299.15,
                        "yHea_y": 0.25,
                        "yCoo_y": 0.05,
                    }}
                elif path == "/inputs/fake-test-id":
                    data = {"status": envelope_status or 200, "payload": {
                        "oveHea_u": {"Unit": "K", "Minimum": 283.15, "Maximum": 303.15},
                        "oveHea_activate": {"Unit": None, "Minimum": None, "Maximum": None},
                        "oveCoo_u": {"Unit": "K", "Minimum": 288.15, "Maximum": 308.15},
                        "oveCoo_activate": {"Unit": None, "Minimum": None, "Maximum": None},
                    }}
                elif path == "/measurements/fake-test-id":
                    data = {"status": 200, "payload": {
                        "TZon_y": {"Unit": "degC" if metadata_fault == "zone_unit" else "K"},
                        "THeaApplied_y": {"Unit": "K"},
                        "TCooApplied_y": {"Unit": "K"},
                        "yHeaApplied_y": {"Unit": "kW" if metadata_fault == "heat_unit" else "1"},
                        "yCooApplied_y": {"Unit": "1"},
                        "yHea_y": {"Unit": "1"},
                        "yCoo_y": {"Unit": "1"},
                    }}
                elif path == "/step/fake-test-id" and request.method == "GET":
                    data = {"status": 200, "payload": step_size["value"]}
                elif path == "/step/fake-test-id" and request.method == "PUT":
                    step_size["value"] = request.post_data_json.get("step")
                    data = {"status": 200, "payload": {"step": 60}}
                elif path == "/advance/fake-test-id":
                    if fault == "timeout":
                        await route.abort("timedout")
                        return
                    advances.append(request.post_data_json)
                    is_release = request.post_data_json.get("oveHea_activate") == 0
                    inflight["count"] += 1
                    inflight["maximum"] = max(inflight["maximum"], inflight["count"])
                    if inflight_stop and not is_release and not inflight["blocked"]:
                        inflight["blocked"] = True
                        advance_entered.set()
                        await release_blocked_advance.wait()
                    model_time["value"] += 60
                    sample = {
                        "time": model_time["value"] + 1 if fault == "wrong_clock" or (is_release and release_fault == "wrong_clock") else model_time["value"],
                        "TZon_y": 293.15 if constant_temperature else 293.35,
                        "yHeaApplied_y": 0.5,
                        "yCooApplied_y": 0,
                        "yHea_y": 0.25,
                        "yCoo_y": 0.05,
                        "oveHea_u": request.post_data_json.get("oveHea_u", 293.15),
                        "oveHea_activate": request.post_data_json.get("oveHea_activate", 0),
                        "oveCoo_u": request.post_data_json.get("oveCoo_u", 299.15),
                        "oveCoo_activate": request.post_data_json.get("oveCoo_activate", 0),
                        "THeaApplied_y": request.post_data_json.get("oveHea_u", 293.15)
                        if request.post_data_json.get("oveHea_activate", 0) == 1 else 293.25 if is_release and release_fault == "wrong_echo" else 293.15,
                        "TCooApplied_y": request.post_data_json.get("oveCoo_u", 299.15)
                        if request.post_data_json.get("oveCoo_activate", 0) == 1 else 299.15,
                    }
                    if fault == "missing_zone":
                        sample.pop("TZon_y")
                    elif fault == "null_zone":
                        sample["TZon_y"] = None
                    elif fault == "null_time":
                        sample["time"] = None
                    data = {"status": 200, "payload": sample}
                    inflight["count"] -= 1
                elif path == "/stop/fake-test-id" and request.method == "PUT":
                    stop_requests["count"] += 1
                    if (startup_stop_retry or release_stop_retry) and stop_requests["count"] == 1:
                        await route.fulfill(status=500, content_type="application/json", body='{"status":500,"message":"injected stop failure"}')
                        return
                    await route.fulfill(status=200, content_type="text/plain", body="OK")
                    return
                else:
                    await route.fulfill(status=404, content_type="text/plain", body="unexpected fake route")
                    return
                await route.fulfill(status=200, content_type="application/json", body=json.dumps(data))

            if bad_config_unit or thermostat_profile:
                async def config_override(route):
                    config_file = "config-thermostat.js" if thermostat_profile else "config.js"
                    config_text = (ROOT / config_file).read_text(encoding="utf-8")
                    if bad_config_unit:
                        config_text = config_text.replace('zoneTemperatureUnit: "K"', 'zoneTemperatureUnit: "degC"')
                    await route.fulfill(status=200, content_type="application/javascript", body=config_text)
                await page.route("**/config.js", config_override)
            await page.route("**/boptest/**", fake_boptest)
            await page.goto(f"http://127.0.0.1:{self.port}/index.html", wait_until="networkidle")
            if preference_roundtrip:
                await page.get_by_role("button", name="Switch temperature units to °C").click()
                await page.get_by_role("button", name="Switch to light theme").click()
                await page.reload(wait_until="networkidle")
                self.assertEqual(await page.locator("#unitToggle").inner_text(), "°C")
                self.assertEqual(await page.locator("#themeToggle").inner_text(), "☀ light")
                self.assertEqual(await page.locator("html").get_attribute("data-theme"), "light")
            if bad_config_unit:
                await page.wait_for_function("document.querySelector('#status').classList.contains('error')", timeout=3000)
                self.assertIn("must use K", await page.locator("#status").inner_text())
                self.assertTrue(await page.locator("#start").is_disabled())
                self.assertFalse(any(path.endswith("/select-async") for _method, path in calls))
                await browser.close()
                return {"calls": calls, "advances": advances}
            await page.get_by_role("button", name="Start").click()
            if cancel_start:
                await page.get_by_text("Waiting for a BOPTEST worker…", exact=True).wait_for(timeout=5000)
                await page.get_by_role("button", name="Stop").click()
                await page.get_by_text("Stopped.", exact=True).wait_for(timeout=5000)
                self.assertIn(("PUT", "/stop/fake-test-id"), calls)
                self.assertFalse(any(path == "/initialize/fake-test-id" for _method, path in calls))
                self.assertFalse(any(path == "/advance/fake-test-id" for _method, path in calls))
                await browser.close()
                return {"calls": calls, "advances": advances}
            if reference_out_of_bounds:
                await page.wait_for_function("document.querySelector('#status').classList.contains('error')", timeout=5000)
                self.assertIn("outside the configured input bounds", await page.locator("#status").inner_text())
                self.assertIn(("PUT", "/stop/fake-test-id"), calls)
                self.assertFalse(any(method == "POST" and path.startswith("/advance/") for method, path in calls))
                await browser.close()
                return {"calls": calls, "advances": advances}
            if metadata_fault:
                await page.wait_for_function("document.querySelector('#status').classList.contains('error')", timeout=5000)
                self.assertIn("does not match BOPTEST metadata", await page.locator("#status").inner_text())
                self.assertFalse(any(method == "POST" and path.startswith("/advance/") for method, path in calls))
                self.assertIn(("PUT", "/stop/fake-test-id"), calls)
                if startup_stop_retry:
                    self.assertIn("Known session stop failed", await page.locator("#status").inner_text())
                    self.assertTrue(await page.locator("#start").is_disabled())
                    self.assertFalse(await page.locator("#stop").is_disabled())
                    await page.get_by_role("button", name="Stop").click()
                    await page.get_by_text("Stopped.", exact=True).wait_for(timeout=3000)
                    self.assertEqual(sum(path.endswith("/select-async") for _method, path in calls), 1)
                    self.assertEqual(stop_requests["count"], 2)
                await browser.close()
                return {"calls": calls, "advances": advances}
            if envelope_status:
                await page.wait_for_function("document.querySelector('#status').classList.contains('error')", timeout=5000)
                self.assertIn(f"BOPTEST {envelope_status}:", await page.locator("#status").inner_text())
                self.assertIn(("PUT", "/stop/fake-test-id"), calls)
                self.assertFalse(any(method == "POST" and path.startswith("/advance/") for method, path in calls))
                await browser.close()
                return {"calls": calls, "advances": advances}
            await page.get_by_text("Model ready.", exact=True).wait_for(timeout=5000)
            self.assertEqual(await page.locator("#setpoint").input_value(), "20.0" if preference_roundtrip else "68.00")
            self.assertEqual(await page.locator("#setpoint").get_attribute("min"), "10.0" if preference_roundtrip else "50.00")
            self.assertEqual(await page.locator("#setpoint").get_attribute("max"), "29.0" if preference_roundtrip else "84.20")
            if minimal_view:
                dots = page.locator("#stepDots .step-dot")
                self.assertEqual(await dots.count(), 60)
                self.assertEqual(await page.locator("#modelDetails").count(), 0)
                if initial_time == 0:
                    self.assertEqual(await page.locator("#stepDots .step-dot.active").count(), 0)
                self.assertEqual(await page.locator("#stepDots .step-dot.pending").count(), 0)
                if initial_time == 3600:
                    self.assertTrue(await dots.nth(59).evaluate("node => node.classList.contains('active')"))
                    self.assertEqual(await page.locator("#stepDots .step-dot.pending").count(), 0)
                    await page.get_by_role("button", name="Step 1 minute").click()
                    await page.get_by_text("Stepped 60 simulated seconds.", exact=True).wait_for(timeout=3000)
                    self.assertIn("3660 s", await page.locator("#modeltime").inner_text())
                    self.assertTrue(await dots.nth(0).evaluate("node => node.classList.contains('active')"))
                    self.assertFalse(await dots.nth(59).evaluate("node => node.classList.contains('active')"))
                await page.get_by_role("button", name="Stop").click()
                await page.get_by_text("Stopped.", exact=True).wait_for(timeout=3000)
                self.assertEqual(len(advances), 2 if initial_time == 3600 else 0)
                await browser.close()
                return {"calls": calls, "advances": advances}
            if preference_roundtrip:
                await page.get_by_role("button", name="Stop").click()
                await page.get_by_text("Stopped.", exact=True).wait_for(timeout=2000)
                self.assertEqual(len(advances), 0)
                await browser.close()
                return {"calls": calls, "advances": advances}
            if invalid_command:
                await page.locator("#setpoint").fill("999")
                await page.get_by_role("button", name="Step 1 minute").click()
                await page.get_by_text("Enter a setpoint", exact=False).wait_for(timeout=2000)
                self.assertEqual(len(advances), 0)
                self.assertEqual(await page.locator("#step").is_disabled(), False)
                await page.get_by_role("button", name="Stop").click()
                await page.get_by_text("Stopped.", exact=True).wait_for(timeout=2000)
                await browser.close()
                return {"calls": calls, "advances": advances}

            if fahrenheit_command:
                await page.locator("#setpoint").fill("75.20")
                for _ in range(10):
                    await page.get_by_role("button", name="Switch temperature units to °C").click()
                    await page.get_by_role("button", name="Switch temperature units to °F").click()
                self.assertEqual(len(advances), 0, "Changing display units must not advance the model.")
                self.assertEqual(await page.locator("#setpoint").input_value(), "75.20")
            else:
                if await page.locator("#unitToggle").inner_text() == "°F":
                    await page.get_by_role("button", name="Switch temperature units to °C").click()
                await page.locator("#setpoint").fill("24.0")
            if auto_run or inflight_stop:
                await page.get_by_role("button", name="Run").click()
                if inflight_stop:
                    await asyncio.wait_for(advance_entered.wait(), timeout=5)
                    await page.get_by_role("button", name="Stop").click()
                    self.assertIn("Stopping after the current step", await page.locator("#status").inner_text())
                    self.assertEqual(stop_requests["count"], 0, "Stop must wait for the in-flight advance")
                    release_blocked_advance.set()
                    await page.get_by_text("Stopped.", exact=True).wait_for(timeout=5000)
                    await page.wait_for_timeout(1200)
                    normal_advances = [row for row in advances if row.get("oveHea_activate") == 1]
                    release_advances = [row for row in advances if row.get("oveHea_activate") == 0]
                    self.assertEqual(len(normal_advances), 1)
                    self.assertEqual(len(release_advances), 1)
                    self.assertEqual(inflight["maximum"], 1)
                    paths = [path for method, path in calls if path in ("/advance/fake-test-id", "/stop/fake-test-id")]
                    self.assertEqual(paths, ["/advance/fake-test-id", "/advance/fake-test-id", "/stop/fake-test-id"])
                elif fault:
                    await page.wait_for_function(
                        "document.querySelector('#status').classList.contains('error')", timeout=5000
                    )
                    await page.wait_for_timeout(1200)
                    self.assertEqual(len(advances), 1, "Auto-run must not replay a failed or uncertain advance")
                    await page.get_by_role("button", name="Stop").click()
                    await page.get_by_text("Stopped.", exact=True).wait_for(timeout=3000)
                    self.assertEqual(len(advances), 1)
                    self.assertEqual(stop_requests["count"], 1)
                else:
                    deadline = asyncio.get_running_loop().time() + 12
                    while sum(row.get("oveHea_activate") == 1 for row in advances) < 3:
                        if asyncio.get_running_loop().time() >= deadline:
                            self.fail(f"Auto-run did not complete three advances: {advances}, status={await page.locator('#status').inner_text()!r}")
                        await page.wait_for_timeout(50)
                    self.assertTrue(await page.locator("#step").is_disabled())
                    self.assertEqual(inflight["maximum"], 1)
                    await page.get_by_role("button", name="Stop").click()
                    await page.get_by_text("Stopped.", exact=True).wait_for(timeout=5000)
                    await page.wait_for_timeout(1200)
                    normal_advances = [row for row in advances if row.get("oveHea_activate") == 1]
                    release_advances = [row for row in advances if row.get("oveHea_activate") == 0]
                    self.assertEqual(len(normal_advances), 3)
                    self.assertEqual(len(release_advances), 1)
                    paths = [path for method, path in calls if path in ("/advance/fake-test-id", "/stop/fake-test-id")]
                    self.assertEqual(paths, ["/advance/fake-test-id"] * 4 + ["/stop/fake-test-id"])
                self.assertEqual(stop_requests["count"], 1)
                await browser.close()
                return {"calls": calls, "advances": advances}
            await page.get_by_role("button", name="Step 1 minute").click()
            if fault is None:
                await page.get_by_text("Stepped 60 simulated seconds.", exact=True).wait_for(timeout=2000)
                if fahrenheit_command:
                    self.assertAlmostEqual(advances[0]["oveHea_u"], 297.15, places=8)
                    self.assertAlmostEqual(advances[0]["oveCoo_u"], 303.15, places=8)
                if constant_temperature:
                    self.assertEqual(await page.locator("#temperature").inner_text(), "20.0°C")
                    self.assertNotIn("PASS", await page.locator("body").inner_text())
                await page.get_by_role("button", name="Stop").click()
                if release_stop_retry:
                    await page.wait_for_timeout(250)
                    self.assertTrue(
                        await page.locator("#status").evaluate("node => node.classList.contains('error')"),
                        f"Expected release/stop failure; saw {await page.locator('#status').inner_text()!r}, calls={calls}, advances={advances}",
                    )
                    self.assertIn("release also failed", await page.locator("#status").inner_text())
                    advances_before_retry = len(advances)
                    await page.get_by_role("button", name="Stop").click()
                    await page.get_by_text("Stopped; release unverified:", exact=False).wait_for(timeout=3000)
                    self.assertIn("release did not restore its initialized applied setpoint", await page.locator("#status").inner_text())
                    self.assertEqual(len(advances), advances_before_retry)
                    self.assertEqual(stop_requests["count"], 2)
                else:
                    await page.get_by_text("Stopped.", exact=True).wait_for(timeout=2000)
            else:
                await page.wait_for_function("document.querySelector('#status').classList.contains('error')", timeout=3000)
                self.assertTrue(await page.locator("#step").is_disabled())
                self.assertEqual(await page.locator("#temperature").inner_text(), "—.-°")
                await page.get_by_role("button", name="Stop").click()
                await page.get_by_text("Stopped.", exact=True).wait_for(timeout=2000)
                self.assertEqual(sum(path == "/advance/fake-test-id" for _method, path in calls), 1)
            self.assertIn(("PUT", "/stop/fake-test-id"), calls)
            await browser.close()
        return {"calls": calls, "advances": advances}

    async def test_invalid_setpoint_rejected_before_dispatch(self):
        await self.run_case(invalid_command=True)

    async def test_missing_temperature_fails_closed(self):
        await self.run_case(fault="missing_zone")

    async def test_null_temperature_fails_closed(self):
        await self.run_case(fault="null_zone")

    async def test_null_time_fails_closed(self):
        await self.run_case(fault="null_time")

    async def test_wrong_clock_delta_fails_closed(self):
        await self.run_case(fault="wrong_clock")

    async def test_ambiguous_timeout_fails_closed(self):
        await self.run_case(fault="timeout")

    async def test_constant_temperature_echo_does_not_claim_physical_pass(self):
        await self.run_case(constant_temperature=True)

    async def test_room_temperature_unit_mismatch_stops_before_advance(self):
        await self.run_case(metadata_fault="zone_unit")

    async def test_heating_feedback_unit_mismatch_stops_before_advance(self):
        await self.run_case(metadata_fault="heat_unit")

    async def test_initialized_applied_setpoint_must_fit_discovered_bounds(self):
        await self.run_case(reference_out_of_bounds=True)

    async def test_minimal_thermostat_view_has_sixty_dots_and_wraps_at_hour(self):
        await self.run_case(minimal_view=True)

    async def test_minimal_thermostat_view_wraps_hourly_dots_after_minute_60(self):
        await self.run_case(minimal_view=True, initial_time=3600)

    async def test_auto_run_completes_three_steps_then_stop_cleans_up_without_replay(self):
        await self.run_case(auto_run=True)

    async def test_auto_run_fault_does_not_replay_uncertain_advance(self):
        await self.run_case(auto_run=True, fault="missing_zone")

    async def test_stop_during_auto_run_waits_for_advance_then_releases_and_stops(self):
        await self.run_case(inflight_stop=True)

    async def test_cancel_queued_start_stops_owned_session(self):
        await self.run_case(queue_start=True, cancel_start=True)

    async def test_startup_stop_failure_keeps_known_session_for_retry(self):
        await self.run_case(metadata_fault="zone_unit", startup_stop_retry=True)

    async def test_uncertain_release_and_failed_stop_retry_sends_stop_only(self):
        await self.run_case(release_fault="wrong_echo", release_stop_retry=True)

    async def test_config_temperature_units_are_always_kelvin(self):
        await self.run_case(bad_config_unit=True)

    async def test_non_200_envelope_status_is_rejected(self):
        await self.run_case(envelope_status=201)

    async def test_optional_thermostat_profile_is_fixed_and_uses_allowlisted_case(self):
        result = await self.run_case(thermostat_profile=True)
        self.assertIn(("POST", "/testcases/single_zone_spawn_thermostat/select-async"), result["calls"])

    async def test_fahrenheit_command_converts_to_kelvin_without_advancing_on_toggle(self):
        await self.run_case(fahrenheit_command=True)

    async def test_theme_and_temperature_units_persist_without_model_advance(self):
        await self.run_case(preference_roundtrip=True)

if __name__ == "__main__":
    unittest.main()
