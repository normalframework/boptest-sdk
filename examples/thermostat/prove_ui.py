"""Live browser smoke for the private isolated upstream BOPTEST bench."""
import asyncio
import json
import math
import re
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent
EVIDENCE = ROOT / "evidence"
URL = "http://127.0.0.1:18221"
TESTID_RE = re.compile(r"/[0-9a-f-]{36}(?=/|$)")


def finite(value):
    return isinstance(value, (int, float)) and math.isfinite(value)


async def main():
    EVIDENCE.mkdir(exist_ok=True)
    calls, advances, errors = [], [], []
    owner = {"testid": None, "stopped": False, "initialized": None}
    summary = {}
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(headless=True)
        page = await browser.new_page(viewport={"width": 1365, "height": 900}, device_scale_factor=1)
        await page.add_init_script("localStorage.setItem('openfdd-units', 'si'); localStorage.setItem('openfdd-ui-theme', 'dark');")
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda message: errors.append(message.text) if message.type == "error" else None)

        def on_request(request):
            if "/boptest/" not in request.url:
                return
            path = request.url.split("/boptest", 1)[-1]
            path = TESTID_RE.sub("/{testid}", path)
            calls.append({"method": request.method, "path": path})

        async def on_response(response):
            path = response.url.split("/boptest", 1)[-1]
            if path.endswith("/select-async") and response.ok:
                try:
                    owner["testid"] = (await response.json()).get("testid")
                except Exception:
                    pass
            if "/advance/" in path and response.ok:
                try:
                    advances.append(await response.json())
                except Exception:
                    advances.append({"http_status": response.status, "non_json": True})
            if "/initialize/" in path and response.ok:
                try:
                    owner["initialized"] = await response.json()
                except Exception:
                    owner["initialized"] = None
            if "/stop/" in path and response.status == 200:
                owner["stopped"] = True

        page.on("request", on_request)
        page.on("response", lambda response: asyncio.create_task(on_response(response)))
        try:
            await page.goto(URL, wait_until="networkidle")
            await page.get_by_role("button", name="Start").click()
            await page.wait_for_function(
                "document.querySelector('#status').textContent === 'Model ready.' || document.querySelector('#status').classList.contains('error')",
                timeout=180000,
            )
            start_status = await page.locator("#status").inner_text()
            if start_status != "Model ready.":
                await page.screenshot(path=str(EVIDENCE / "start-failure.png"), full_page=True)
                raise RuntimeError(f"Start failed: {start_status}")

            initial = {
                "temperature_display": await page.locator("#temperature").inner_text(),
                "model_time_display": await page.locator("#modeltime").inner_text(),
                "hvac_display": await page.locator("#hvac").inner_text(),
                "setpoint_c": await page.locator("#setpoint").input_value(),
                "setpoint_min_c": await page.locator("#setpoint").get_attribute("min"),
                "setpoint_max_c": await page.locator("#setpoint").get_attribute("max"),
            }

            # Rejected locally: no POST /advance is sent for an out-of-range target.
            sent_before = sum(c["method"] == "POST" and "/advance/" in c["path"] for c in calls)
            await page.locator("#setpoint").fill("999")
            await page.get_by_role("button", name="Step 1 minute").click()
            await page.get_by_text("Enter a setpoint", exact=False).wait_for(timeout=3000)
            out_of_range_rejected = sent_before == sum(
                c["method"] == "POST" and "/advance/" in c["path"] for c in calls
            )
            await page.locator("#setpoint").fill("25.0")

            await page.screenshot(path=str(EVIDENCE / "desktop.png"), full_page=True)
            for _ in range(40):
                previous_time = await page.locator("#modeltime").inner_text()
                await page.get_by_role("button", name="Step 1 minute").click()
                await page.wait_for_function(
                    "old => document.querySelector('#modeltime').textContent !== old",
                    arg=previous_time,
                    timeout=30000,
                )
            manual_deadline = asyncio.get_running_loop().time() + 5
            while len(advances) < 40:
                if asyncio.get_running_loop().time() >= manual_deadline:
                    raise RuntimeError(f"Only {len(advances)} manual advance responses were observed")
                await page.wait_for_timeout(25)
            held = {
                "temperature_display": await page.locator("#temperature").inner_text(),
                "model_time_display": await page.locator("#modeltime").inner_text(),
                "hvac_display": await page.locator("#hvac").inner_text(),
                "status": await page.locator("#status").inner_text(),
            }
            await page.screenshot(path=str(EVIDENCE / "desktop-held.png"), full_page=True)
            count_before_toggles = len(advances)
            await page.locator("#unitToggle").click()
            displayed_f = float((await page.locator("#temperature").inner_text()).removesuffix("°F"))
            displayed_c = float(held["temperature_display"].removesuffix("°C"))
            assert abs(displayed_f - (displayed_c * 9 / 5 + 32)) < 0.1
            await page.locator("#themeToggle").click()
            await page.screenshot(path=str(EVIDENCE / "light-fahrenheit.png"), full_page=True)
            await page.locator("#unitToggle").click()
            assert len(advances) == count_before_toggles, "Presentation toggles advanced the model"
            await page.set_viewport_size({"width": 390, "height": 844})
            await page.screenshot(path=str(EVIDENCE / "mobile-held.png"), full_page=True)
            assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), "Mobile layout overflow"

            auto_run_start = len(advances)
            await page.get_by_role("button", name="Run").click()
            deadline = asyncio.get_running_loop().time() + 15
            while len(advances) < auto_run_start + 3:
                if asyncio.get_running_loop().time() >= deadline:
                    raise RuntimeError(f"Run did not return three advances; got {len(advances) - auto_run_start}")
                await page.wait_for_timeout(50)
            await page.get_by_role("button", name="Stop").click()
            await page.get_by_text("Stopped.", exact=False).wait_for(timeout=45000)
            await page.wait_for_timeout(1200)
            summary["auto_run_steps"] = len(advances) - auto_run_start - 1  # Excludes the release advance.
            summary["auto_run_stopped_without_replay"] = len(advances) == auto_run_start + 4
            assert summary["auto_run_steps"] == 3, f"Expected three Run advances and one release; got {len(advances) - auto_run_start} total"
            assert summary["auto_run_stopped_without_replay"], "Run advanced after Stop or release was missing"

            await page.wait_for_timeout(150)
            summary["init_display"] = initial
            summary["held_display"] = held
            summary["out_of_range_rejected_before_advance"] = out_of_range_rejected
            summary["stop_ui_status"] = await page.locator("#status").inner_text()
        finally:
            # Test ID stays in process memory only. If the UI did not stop its known
            # session, make one bounded cleanup request to that exact ID.
            if owner["testid"] and not owner["stopped"]:
                try:
                    response = await page.request.put(
                        f"{URL}/boptest/stop/{owner['testid']}", timeout=15000
                    )
                    owner["stopped"] = response.status == 200
                    await response.dispose()
                except Exception as error:
                    summary["fallback_stop_error"] = str(error)
            await browser.close()

    def unwrap(response):
        return response.get("payload", response) if isinstance(response, dict) else {}

    samples = []
    for response in advances:
        row = unwrap(response)
        if isinstance(row, dict) and isinstance(row.get("time"), (int, float)):
            samples.append({
                "time_s": row.get("time"),
                "zone_temperature_K": row.get("TZon_y"),
                "heating_applied_normalized": row.get("yHeaApplied_y"),
                "cooling_applied_normalized": row.get("yCooApplied_y"),
                "heat_setpoint_echo_K": row.get("oveHea_u"),
                "heat_activation_echo": row.get("oveHea_activate"),
                "cool_setpoint_echo_K": row.get("oveCoo_u"),
                "cool_activation_echo": row.get("oveCoo_activate"),
                "heating_applied_setpoint_K": row.get("THeaApplied_y"),
                "cooling_applied_setpoint_K": row.get("TCooApplied_y"),
            })

    held_sample = samples[39] if len(samples) >= 40 else None
    initial_payload = unwrap(owner["initialized"]) if owner["initialized"] is not None else {}
    correlation = None
    if held_sample and summary.get("held_display") and finite(held_sample.get("zone_temperature_K")):
        display_temp = float(summary["held_display"]["temperature_display"].removesuffix("°C"))
        display_time = int(summary["held_display"]["model_time_display"].split("·")[-1].strip().split()[0])
        correlation = {
            "display_temperature_c": display_temp,
            "api_temperature_c": round(held_sample["zone_temperature_K"] - 273.15, 1),
            "temperature_matches": abs(display_temp - (held_sample["zone_temperature_K"] - 273.15)) <= 0.051,
            "display_time_s": display_time,
            "api_time_s": held_sample["time_s"],
            "time_matches": display_time == held_sample["time_s"],
        }

    step_rows = samples[:-1] if samples else []
    release_row = samples[-1] if samples else {}
    expected_heat_k = 25.0 + 273.15
    expected_cool_k = expected_heat_k + 6.0
    valid_clock = len(samples) == 44 and all(
        finite(row.get("time_s"))
        and abs(row["time_s"] - (index + 1) * 60) < 1e-6
        for index, row in enumerate(samples)
    )
    held_commands_ok = len(step_rows) == 43 and all(
        row.get("heat_activation_echo") == 1
        and row.get("cool_activation_echo") == 1
        and finite(row.get("heat_setpoint_echo_K"))
        and abs(row["heat_setpoint_echo_K"] - expected_heat_k) <= 0.01
        and finite(row.get("cool_setpoint_echo_K"))
        and abs(row["cool_setpoint_echo_K"] - expected_cool_k) <= 0.01
        for row in step_rows[:40]
    )
    auto_run_commands_ok = len(step_rows[40:]) == 3 and all(
        row.get("heat_activation_echo") == 1
        and row.get("cool_activation_echo") == 1
        and finite(row.get("heat_setpoint_echo_K"))
        and abs(row["heat_setpoint_echo_K"] - expected_heat_k) <= 0.01
        and finite(row.get("cool_setpoint_echo_K"))
        and abs(row["cool_setpoint_echo_K"] - expected_cool_k) <= 0.01
        for row in step_rows[40:]
    )
    release_ok = (
        release_row.get("heat_activation_echo") == 0
        and release_row.get("cool_activation_echo") == 0
        and isinstance(initial_payload, dict)
    )
    if release_ok:
        initial_sample = initial_payload
        release_ok = (
            finite(release_row.get("heating_applied_setpoint_K"))
            and finite(initial_sample.get("THeaApplied_y"))
            and abs(release_row["heating_applied_setpoint_K"] - initial_sample["THeaApplied_y"]) <= 0.01
            and finite(release_row.get("cooling_applied_setpoint_K"))
            and finite(initial_sample.get("TCooApplied_y"))
            and abs(release_row["cooling_applied_setpoint_K"] - initial_sample["TCooApplied_y"]) <= 0.01
        )

    result = {
        "status": "PASS" if valid_clock and held_commands_ok and auto_run_commands_ok and release_ok
        and summary.get("auto_run_stopped_without_replay") and summary.get("out_of_range_rejected_before_advance")
        and not errors and owner["stopped"] and correlation
        and correlation["temperature_matches"] and correlation["time_matches"] else "FAIL",
        "scope": "upstream BOPTEST 0.9.0 single_zone_spawn_g36 UI lifecycle smoke; coupled idealized one-zone testcase only, not site or NF qualification",
        **summary,
        "test_id_in_public_receipt": False,
        "requested_60s_manual_steps": 40,
        "advance_responses_including_release": len(samples),
        "api_session_stopped": owner["stopped"],
        "display_vs_api_correlation": correlation,
        "all_40_command_echoes_verified": held_commands_ok,
        "three_auto_run_command_echoes_verified": auto_run_commands_ok,
        "release_restored_initial_applied_setpoints": release_ok,
        "60_second_clock_sequence_verified": valid_clock,
        "held_temperature_rise_K": (samples[39]["zone_temperature_K"] - samples[0]["zone_temperature_K"])
        if len(samples) >= 40 and finite(samples[39].get("zone_temperature_K"))
        and finite(samples[0].get("zone_temperature_K")) else None,
        "held_peak_heating_applied_normalized": max(
            (sample["heating_applied_normalized"] for sample in samples[:-1]
             if finite(sample.get("heating_applied_normalized"))), default=None,
        ),
        "advance_samples_first_mid_held_auto_run_release": [samples[0], samples[19], samples[39], samples[42], samples[-1]]
        if len(samples) >= 44 else samples,
        "api_call_sequence": calls,
        "browser_errors": errors,
    }
    (EVIDENCE / "ui-smoke.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    if result["status"] != "PASS":
        raise SystemExit("UI/API lifecycle smoke failed; review retained receipt")


asyncio.run(main())
