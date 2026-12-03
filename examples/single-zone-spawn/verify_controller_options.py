"""Verify both locally compiled FMUs through the pinned upstream BOPTEST TestCase."""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, "/boptest/lib")
from testcase import TestCase

ROOT = Path(__file__).resolve().parent
EPS = 1e-6
STEP_S = 60


def checked(result):
    status, message, payload = result
    if status != 200 or payload is None:
        raise RuntimeError(f"BOPTEST TestCase call failed ({status}): {message}")
    return payload


def close(case: TestCase) -> None:
    try:
        case.fmu.terminate()
    finally:
        case.fmu.free_instance()


def near(actual, expected, label, tolerance=EPS):
    if not math.isfinite(float(actual)) or abs(float(actual) - float(expected)) > tolerance:
        raise AssertionError(f"{label}: got {actual}, expected {expected}")


def advance(case: TestCase, signals=None):
    before = case.start_time
    sent = signals or {}
    result = checked(case.advance(sent))
    delta = case.start_time - before
    if abs(delta - STEP_S) > EPS:
        raise AssertionError(f"advance moved model time by {delta}s, expected {STEP_S}s")
    trace_keys = ("TZon_y", "oveHea_y", "oveCoo_y", "yHea_y", "yCoo_y", "yHeaApplied_y", "yCooApplied_y")
    print(json.dumps({"trace": True, "from_s": before, "to_s": case.start_time, "sent": sent,
                      "observed": {key: result.get(key) for key in trace_keys}}, sort_keys=True), flush=True)
    return result


def clipped_setpoint(value):
    return max(283.15, min(303.15, float(value)))


def run_variant(name: str, model_name: str, exercise_thermostat: bool):
    os.chdir("/boptest")
    relative_fmu = "case/wrapped.fmu" if model_name == "cdl" else "case-thermostat/wrapped.fmu"
    fmu = ROOT / relative_fmu
    case = TestCase(str(fmu), "/boptest/lib/forecast/forecast_uncertainty_params.json")
    try:
        inputs = checked(case.get_inputs())
        required = {
            "oveHeaCmd_activate", "oveHeaCmd_u", "oveCooCmd_activate", "oveCooCmd_u",
            "oveHea_activate", "oveHea_u", "oveCoo_activate", "oveCoo_u",
        }
        missing = required - inputs.keys()
        if missing:
            raise AssertionError(f"{name} FMU is missing inputs: {sorted(missing)}")
        for point in ("oveHeaCmd_u", "oveCooCmd_u"):
            if inputs[point]["Minimum"] != 0 or inputs[point]["Maximum"] != 1:
                raise AssertionError(f"{name} {point} bounds are not [0, 1]")
        heat_probe_setpoint = float(inputs["oveHea_u"]["Maximum"])
        cool_probe_setpoint = float(inputs["oveCoo_u"]["Maximum"])
        if not math.isfinite(heat_probe_setpoint) or not math.isfinite(cool_probe_setpoint):
            raise AssertionError(f"{name} setpoint input bounds are not finite")
        checked(case.set_step(STEP_S))
        checked(case.initialize(start_time=0, warmup_period=0, end_time=3600))

        # Start both variants from the same initialization and issue identical,
        # fully external commands before comparing physical outputs.
        heat = advance(case, {"oveHeaCmd_activate": 1, "oveHeaCmd_u": 0.5})
        near(heat["yHeaApplied_y"], 0.5, f"{name} external heat applied")
        near(heat["yCooApplied_y"], 0, f"{name} inactive cool suppressed")
        near(heat["PGas_y"], 15000 * 0.5 / 0.8, f"{name} heat physical response", 0.1)

        zero = advance(case, {"oveHeaCmd_activate": 1, "oveHeaCmd_u": 0, "oveCooCmd_activate": 0})
        near(zero["yHeaApplied_y"], 0, f"{name} activated zero held")
        near(zero["PGas_y"], 0, f"{name} zero heat power", 0.1)

        cool = advance(case, {"oveHeaCmd_activate": 0, "oveCooCmd_activate": 1, "oveCooCmd_u": 0.25})
        near(cool["yCooApplied_y"], 0.25, f"{name} external cool applied")
        near(cool["yHeaApplied_y"], 0, f"{name} inactive heat suppressed")
        near(cool["PEle_y"], 20000 * 0.25 / 3 + 300, f"{name} cooling and fan power", 0.1)

        released = advance(case, {"oveHeaCmd_activate": 0, "oveCooCmd_activate": 0})
        near(released["yHeaApplied_y"], released["yHea_y"], f"{name} release restores selected heat reference")
        near(released["yCooApplied_y"], released["yCoo_y"], f"{name} release restores selected cool reference")
        if released["yHea_y"] > EPS and released["yCoo_y"] > EPS:
            raise AssertionError(f"{name} internal controller requested simultaneous heating and cooling")

        external_trace = [heat, zero, cool]
        probe_held = advance(case, {
            "oveHea_activate": 1, "oveHea_u": heat_probe_setpoint,
            "oveCoo_activate": 1, "oveCoo_u": cool_probe_setpoint,
            "oveHeaCmd_activate": 1, "oveHeaCmd_u": 0,
            "oveCooCmd_activate": 0,
        })
        probe_held_time = case.start_time
        near(probe_held["yHeaApplied_y"], 0, f"{name} release probe holds active zero")
        if probe_held["yHea_y"] <= 0.01:
            raise AssertionError(f"{name} release probe did not excite internal heating: {probe_held['yHea_y']}")
        if probe_held["yCoo_y"] > EPS:
            raise AssertionError(f"{name} release probe unexpectedly requested cooling: {probe_held['yCoo_y']}")

        probe_released = advance(case, {
            "oveHeaCmd_activate": 0, "oveCooCmd_activate": 0,
            "oveHea_activate": 1, "oveHea_u": heat_probe_setpoint,
            "oveCoo_activate": 1, "oveCoo_u": cool_probe_setpoint,
        })
        probe_released_time = case.start_time
        if probe_released["yHeaApplied_y"] <= 0.01:
            raise AssertionError(f"{name} release probe did not restore a positive internal request")
        near(probe_released["yHeaApplied_y"], probe_released["yHea_y"], f"{name} probe release follows internal heating")
        if probe_released["yHeaApplied_y"] - probe_held["yHeaApplied_y"] <= 0.01:
            raise AssertionError(f"{name} release probe applied heat did not change from held zero")

        cleared = advance(case, {"oveHea_activate": 0, "oveCoo_activate": 0})
        near(cleared["yHeaApplied_y"], cleared["yHea_y"], f"{name} cleared probe restores selected internal request")

        thermostat_trace = []
        if exercise_thermostat:
            # Drive the compiled Modelica thermostat through real setpoint
            # override ports. The ambient plant temperature is read from each
            # preceding advance; no Python controller replica is involved.
            t = cleared["TZon_y"]
            heat_on = advance(case, {"oveHea_activate": 1, "oveHea_u": clipped_setpoint(t + 1.0)})
            near(heat_on["yHea_y"], 1, "thermostat heating crossed on threshold")
            near(heat_on["yCoo_y"], 0, "thermostat heating does not call cooling")
            thermostat_trace.append(heat_on)

            t = heat_on["TZon_y"]
            heat_off = advance(case, {"oveHea_activate": 1, "oveHea_u": clipped_setpoint(t - 1.0)})
            near(heat_off["yHea_y"], 0, "thermostat heating crossed off threshold")
            thermostat_trace.append(heat_off)

            t = heat_off["TZon_y"]
            cool_on = advance(case, {
                "oveHea_activate": 1, "oveHea_u": 283.15,
                "oveCoo_activate": 1, "oveCoo_u": clipped_setpoint(t - 1.0),
            })
            near(cool_on["yCoo_y"], 1, "thermostat cooling crossed on threshold")
            near(cool_on["yHea_y"], 0, "thermostat cooling does not call heating")
            thermostat_trace.append(cool_on)

            t = cool_on["TZon_y"]
            cool_off = advance(case, {"oveCoo_activate": 1, "oveCoo_u": clipped_setpoint(t + 1.0)})
            near(cool_off["yCoo_y"], 0, "thermostat cooling crossed off threshold")
            near(cool_off["yHea_y"], 0, "thermostat deadband is off")
            thermostat_trace.append(cool_off)

            reset = advance(case, {"oveHea_activate": 0, "oveCoo_activate": 0})
            thermostat_trace.append(reset)

        return {
            "mode": name,
            "fmu": str(fmu),
            "external_command_steps": len(external_trace),
            "external_trace": [{k: v[k] for k in ("TZon_y", "PGas_y", "PEle_y")} for v in external_trace],
            "released_internal": {"heat": released["yHea_y"], "cool": released["yCoo_y"]},
            "release_probe": {
                "setpoints_K": {"heat": heat_probe_setpoint, "cool": cool_probe_setpoint},
                "held_time_s": probe_held_time,
                "held_internal_heat": probe_held["yHea_y"],
                "held_applied_heat": probe_held["yHeaApplied_y"],
                "released_time_s": probe_released_time,
                "released_internal_heat": probe_released["yHea_y"],
                "released_applied_heat": probe_released["yHeaApplied_y"],
                "setpoint_override_deactivation_sent": True,
            },
            "thermostat_checks": len(thermostat_trace),
            "final_model_time_s": case.start_time,
        }
    finally:
        close(case)


def main():
    results = [
        run_variant("ASHRAE G36 default", "cdl", False),
        run_variant("thermostat baseline", "thermostat", True),
    ]
    for index in range(3):
        left = results[0]["external_trace"][index]
        right = results[1]["external_trace"][index]
        for key in ("TZon_y", "PGas_y", "PEle_y"):
            near(left[key], right[key], f"same-physics external comparison step {index} {key}", 1e-6)
    print(json.dumps({"result": "PASS", "step_seconds": STEP_S, "variants": results}, indent=2))


if __name__ == "__main__":
    main()

