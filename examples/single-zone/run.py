#!/usr/bin/env python3
"""Run a bounded control-and-release example against an upstream BOPTEST server."""
from __future__ import annotations

import argparse
import json
import math
import sys
import urllib.error
import urllib.request


class BoptestHTTPError(RuntimeError):
    pass


class BoptestREST:
    """Small standard-library-only client for the upstream BOPTEST REST API."""

    def __init__(self, base_url: str, timeout_s: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.timeout_s = timeout_s
        self.testid: str | None = None

    def request(self, method: str, path: str, body: dict | None = None, timeout_s: float | None = None):
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(self.base_url + "/" + path.lstrip("/"), data=data,
                                     headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout_s or self.timeout_s) as response:
                raw = response.read()
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError) as exc:
            detail = exc.read().decode("utf-8", "replace") if isinstance(exc, urllib.error.HTTPError) else str(exc)
            raise BoptestHTTPError(f"{method} {path} failed: {detail[:300]}") from exc
        if method == "PUT" and path.startswith("stop/"):
            return raw.decode("utf-8", "replace")
        try:
            result = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise BoptestHTTPError(f"{method} {path} returned invalid JSON") from exc
        if isinstance(result, dict) and "status" in result and result["status"] != 200:
            raise BoptestHTTPError(f"{method} {path}: {result.get('message', result['status'])}")
        return result

    def payload(self, method: str, path: str, body: dict | None = None, timeout_s: float | None = None):
        response = self.request(method, path, body, timeout_s)
        if not isinstance(response, dict) or "payload" not in response:
            raise BoptestHTTPError(f"{method} {path} response has no payload")
        return response["payload"]

    def start(self, testcase: str, start_time: float, step_s: float):
        selected = self.request("POST", f"testcases/{testcase}/select", timeout_s=900)
        if not isinstance(selected, dict) or not selected.get("testid"):
            raise BoptestHTTPError("testcase selection did not return a testid")
        self.testid = str(selected["testid"])
        try:
            initial = self.payload("PUT", f"initialize/{self.testid}",
                                   {"start_time": start_time, "warmup_period": 0}, timeout_s=600)
            self.payload("PUT", f"step/{self.testid}", {"step": step_s})
            actual = float(self.payload("GET", f"step/{self.testid}"))
            if abs(actual - step_s) > 1e-6:
                raise BoptestHTTPError(f"step is {actual}, expected {step_s}")
            return initial
        except Exception as original:
            try:
                self.stop()
            except Exception as cleanup:
                raise BoptestHTTPError(f"{original}; session cleanup failed: {cleanup}") from original
            raise

    def stop(self):
        if self.testid is not None:
            testid = self.testid
            self.request("PUT", f"stop/{testid}")
            self.testid = None


def _finite(value) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


def _run_phase(client: BoptestREST, phase: str, steps: int, signals: dict,
               expected_previous_time: float, step_s: float, record_input: str,
               command_value: float | None = None):
    rows = []
    previous_time = expected_previous_time
    for _ in range(steps):
        sample = client.payload("POST", f"advance/{client.testid}", signals)
        current_time = sample.get("time")
        temperature = sample.get("zon_reaTRooAir_y")
        if not _finite(current_time) or abs(current_time - previous_time - step_s) > 1e-6:
            raise BoptestHTTPError(f"{phase}: model time did not advance by {step_s} seconds")
        if not _finite(temperature):
            raise BoptestHTTPError(f"{phase}: zone temperature is missing or non-finite")
        echo = sample.get(record_input)
        if command_value is not None and (not _finite(echo) or abs(echo - command_value) > 1e-6):
            raise BoptestHTTPError(f"{phase}: input echo {echo!r} did not match command {command_value}")
        rows.append(sample)
        previous_time = float(current_time)
    return previous_time, rows


def run_example(client: BoptestREST, testcase="bestest_air", start_time=0.0,
                minutes=120, step_s=60.0, heating_setpoint_K=298.15):
    if type(minutes) is not int or minutes < 6 or minutes % 3:
        raise ValueError("minutes must be at least 6 and divisible by 3")
    if not _finite(start_time) or start_time < 0:
        raise ValueError("start_time must be finite nonnegative model-year seconds")
    if not _finite(step_s) or step_s != 60:
        raise ValueError("this example requires a 60-second step")
    if not _finite(heating_setpoint_K):
        raise ValueError("heating setpoint must be a finite number")
    baseline_steps = minutes // 6
    held_steps = minutes // 3
    release_steps = minutes - baseline_steps - held_steps
    input_name = "con_oveTSetHea_u"
    activation_name = "con_oveTSetHea_activate"
    version_payload = client.payload("GET", "version")
    server_version = version_payload.get("version") if isinstance(version_payload, dict) else None
    if not isinstance(server_version, str) or not server_version:
        raise BoptestHTTPError("BOPTEST /version did not provide a version string")
    if server_version != "0.9.0":
        raise BoptestHTTPError(f"expected BOPTEST 0.9.0, received {server_version}")
    initial = client.start(testcase, start_time, step_s)
    try:
        inputs = client.payload("GET", f"inputs/{client.testid}")
        measurements = client.payload("GET", f"measurements/{client.testid}")
        meta = inputs.get(input_name)
        if not isinstance(meta, dict):
            raise BoptestHTTPError(f"{testcase} does not declare {input_name}")
        low, high = meta.get("Minimum"), meta.get("Maximum")
        if meta.get("Unit") != "K":
            raise BoptestHTTPError("heating setpoint metadata must declare kelvin")
        if not (_finite(low) and _finite(high) and low <= heating_setpoint_K <= high):
            raise ValueError(f"requested setpoint {heating_setpoint_K} is outside {low}..{high} {meta.get('Unit')}")
        for required in ("zon_reaTRooAir_y", "fcu_reaPCoo_y", "fcu_reaPHea_y"):
            if required not in measurements:
                raise BoptestHTTPError(f"{testcase} does not declare expected measurement {required}")
        baseline_echo = initial.get(input_name)
        if not _finite(baseline_echo):
            raise BoptestHTTPError("initialize response did not include the default heating setpoint echo")
        if not _finite(initial.get("time")) or abs(initial["time"] - start_time) > 1e-6:
            raise BoptestHTTPError("initialize did not confirm the requested model time")
        if not _finite(initial.get("zon_reaTRooAir_y")):
            raise BoptestHTTPError("initialize did not provide a finite room temperature")

        t = float(initial["time"])
        t, baseline = _run_phase(client, "baseline", baseline_steps, {}, t, step_s, input_name)
        held_start_temperature = float(baseline[-1]["zon_reaTRooAir_y"])
        if held_start_temperature >= heating_setpoint_K - 1.0:
            return {
                "status": "INCONCLUSIVE",
                "reason": "baseline zone temperature is within 1 K of the requested heating setpoint; the heating-response check is not eligible",
                "qualification_scope": "upstream BOPTEST bestest_air example only; not NF controller or site qualification",
                "testcase": testcase,
                "boptest_version": server_version,
                "baseline_end_temperature_K": held_start_temperature,
                "requested_heating_setpoint_K": heating_setpoint_K,
                "simulation_time_end_s": t,
                "steps": {"baseline": len(baseline), "held": 0, "released": 0},
            }
        t, held = _run_phase(client, "held", held_steps,
                             {input_name: heating_setpoint_K, activation_name: 1.0},
                             t, step_s, input_name, heating_setpoint_K)
        t, released = _run_phase(client, "release", release_steps,
                                 {activation_name: 0.0}, t, step_s, input_name)
        final_echo = released[-1][input_name]
        if not _finite(final_echo) or abs(final_echo - baseline_echo) > 1e-6:
            raise BoptestHTTPError(f"release echo {final_echo!r} did not return to initial {baseline_echo}")
        if released[-1].get(activation_name) != 0:
            raise BoptestHTTPError("release response did not echo inactive activation")

        all_rows = baseline + held + released
        def phase_summary(rows, start_sample):
            return {
                "temperature_start_K": start_sample["zon_reaTRooAir_y"],
                "temperature_end_K": rows[-1]["zon_reaTRooAir_y"],
                "temperature_min_K": min(row["zon_reaTRooAir_y"] for row in rows),
                "temperature_max_K": max(row["zon_reaTRooAir_y"] for row in rows),
                "max_heating_power_W": max(row["fcu_reaPHea_y"] for row in rows),
                "max_cooling_power_W": max(row["fcu_reaPCoo_y"] for row in rows),
                "heating_energy_kWh": sum(float(row["fcu_reaPHea_y"]) for row in rows) * step_s / 3_600_000,
                "cooling_electricity_kWh": sum(float(row["fcu_reaPCoo_y"]) for row in rows) * step_s / 3_600_000,
            }
        held_temperature_rise = held[-1]["zon_reaTRooAir_y"] - held_start_temperature
        release_temperature_fall = held[-1]["zon_reaTRooAir_y"] - released[-1]["zon_reaTRooAir_y"]
        checks = {
            "held_heating_power_above_100W": max(row["fcu_reaPHea_y"] for row in held) > 100.0,
            "held_temperature_rise_at_least_0_5K": held_temperature_rise >= 0.5,
            "release_activation_and_echo_restored": released[-1].get(activation_name) == 0
            and abs(final_echo - baseline_echo) <= 1e-6,
            "release_temperature_fall_at_least_0_25K": release_temperature_fall >= 0.25,
        }
        result = {
            "status": "PASS" if all(checks.values()) else "FAIL",
            "qualification_scope": "upstream BOPTEST bestest_air example only; not NF controller or site qualification",
            "testcase": testcase,
            "boptest_version": server_version,
            "input": input_name,
            "unit": meta.get("Unit"),
            "metadata_bounds": [low, high],
            "command": heating_setpoint_K,
            "initial_input_echo": baseline_echo,
            "released_input_echo": final_echo,
            "step_seconds": step_s,
            "steps": {"baseline": len(baseline), "held": len(held), "released": len(released)},
            "simulation_time_start_s": initial.get("time"),
            "simulation_time_end_s": t,
            "temperature_K": {"start": initial.get("zon_reaTRooAir_y"), "end": released[-1]["zon_reaTRooAir_y"],
                              "minimum": min(row["zon_reaTRooAir_y"] for row in all_rows),
                              "maximum": max(row["zon_reaTRooAir_y"] for row in all_rows)},
            "phase_measurements": {
                "baseline": phase_summary(baseline, initial),
                "held": phase_summary(held, baseline[-1]),
                "released": phase_summary(released, held[-1]),
            },
            "measured_power_W_end": {key: released[-1][key] for key in ("fcu_reaPCoo_y", "fcu_reaPHea_y")},
            "input_echo_check": "held value matched each BOPTEST advance payload; release activation was 0 and value returned to initialization echo",
            "physical_response_checks": checks,
            "held_temperature_rise_K": held_temperature_rise,
            "release_temperature_fall_K": release_temperature_fall,
        }
        for key in ("fcu_reaPCoo_y", "fcu_reaPHea_y"):
            if any(not _finite(row.get(key)) for row in all_rows):
                raise BoptestHTTPError(f"{key} contains a missing or non-finite measurement")
        # Approximate integration of reported samples; no interval-average guarantee or setpoint-based KPI.
        result["measured_energy_kWh"] = {
            "cooling_electricity": sum(float(row["fcu_reaPCoo_y"]) for row in all_rows) * step_s / 3_600_000,
            "heating_thermal": sum(float(row["fcu_reaPHea_y"]) for row in all_rows) * step_s / 3_600_000,
            "method": "rectangular integration of BOPTEST reported power samples at one-minute intervals; approximate benchmark energy, not a KPI or site energy",
        }
        return result
    finally:
        original = sys.exc_info()[1]
        try:
            client.stop()
        except Exception as cleanup:
            if original is not None:
                raise BoptestHTTPError(f"{original}; session cleanup failed: {cleanup}") from original
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:18080")
    parser.add_argument("--testcase", default="bestest_air")
    parser.add_argument("--minutes", type=int, default=120)
    parser.add_argument("--start-time", type=float, default=0)
    parser.add_argument("--heating-setpoint-k", type=float, default=298.15)
    args = parser.parse_args(argv)
    try:
        result = run_example(BoptestREST(args.url), args.testcase, args.start_time,
                             args.minutes, 60.0, args.heating_setpoint_k)
    except Exception as exc:
        print(json.dumps({"status": "FAIL", "error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "PASS" else (2 if result["status"] == "INCONCLUSIVE" else 1)


if __name__ == "__main__":
    sys.exit(main())
