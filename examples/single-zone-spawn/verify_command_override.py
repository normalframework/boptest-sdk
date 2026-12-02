"""Exercise the command/release seam through the pinned BOPTEST TestCase."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, "/boptest/lib")
from testcase import TestCase

ROOT = Path(__file__).resolve().parent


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


def main() -> None:
    os.chdir("/boptest")
    case = TestCase(
        str(ROOT / "case/wrapped.fmu"),
        "/boptest/lib/forecast/forecast_uncertainty_params.json",
    )
    try:
        inputs = checked(case.get_inputs())
        expected = {
            "oveHeaCmd_activate", "oveHeaCmd_u",
            "oveCooCmd_activate", "oveCooCmd_u",
        }
        missing = expected - inputs.keys()
        if missing:
            raise AssertionError(f"FMU is missing command override inputs: {sorted(missing)}")
        for name in ("oveHeaCmd_u", "oveCooCmd_u"):
            if inputs[name]["Minimum"] != 0 or inputs[name]["Maximum"] != 1:
                raise AssertionError(f"{name} does not expose the normalized [0, 1] bounds")
        checked(case.set_step(60))

        baseline = checked(case.advance({}))
        if abs(baseline["yHeaApplied_y"] - baseline["yHea_y"]) > 1e-6:
            raise AssertionError("Internal-reference mode does not apply the G36 heat request")
        if abs(baseline["yCooApplied_y"] - baseline["yCoo_y"]) > 1e-6:
            raise AssertionError("Internal-reference mode does not apply the G36 cool request")

        external = checked(case.advance({
            "oveHeaCmd_activate": 1,
            "oveHeaCmd_u": 0.5,
        }))
        if abs(external["yHeaApplied_y"] - 0.5) > 1e-6:
            raise AssertionError("External normalized heating command was not applied")
        if abs(external["yCooApplied_y"]) > 1e-6:
            raise AssertionError("An inactive cooling channel fell back to the internal reference")
        expected_gas = 15000 * 0.5 / 0.8
        if abs(external["PGas_y"] - expected_gas) > 0.1:
            raise AssertionError("Heating command did not produce the expected ideal-coil gas power")

        external_cool = checked(case.advance({
            "oveHeaCmd_activate": 0,
            "oveCooCmd_activate": 1,
            "oveCooCmd_u": 0.25,
        }))
        if abs(external_cool["yCooApplied_y"] - 0.25) > 1e-6:
            raise AssertionError("External normalized cooling command was not applied")
        if abs(external_cool["yHeaApplied_y"]) > 1e-6 or abs(external_cool["PGas_y"]) > 0.1:
            raise AssertionError("An inactive heating channel fell back to the internal reference")

        external_zero = checked(case.advance({
            "oveHeaCmd_activate": 1,
            "oveHeaCmd_u": 0,
            "oveCooCmd_activate": 0,
        }))
        if abs(external_zero["yHeaApplied_y"]) > 1e-6 or abs(external_zero["PGas_y"]) > 0.1:
            raise AssertionError("An activated zero heating command was treated as release")

        released = checked(case.advance({
            "oveHeaCmd_activate": 0,
            "oveCooCmd_activate": 0,
        }))
        if abs(released["yHeaApplied_y"] - released["yHea_y"]) > 1e-6:
            raise AssertionError("Releasing external ownership did not return to the G36 heat request")
        if abs(released["yCooApplied_y"] - released["yCoo_y"]) > 1e-6:
            raise AssertionError("Releasing external ownership did not return to the G36 cool request")

        print(json.dumps({
            "result": "PASS",
            "backend": "upstream BOPTEST TestCase 0.9.0",
            "steps": 5,
            "checks": [
                "independent BOPTEST activation ports default to internal G36 requests",
                "normalized heat/cool input metadata bounds are [0, 1]",
                "heat-only and cool-only ownership suppresses the other internal request",
                "external zero is a held command, not a release",
                "physical gas power reflects the applied heating request",
                "releasing both channels returns to internal G36 requests",
            ],
            "external_heat_applied": external["yHeaApplied_y"],
            "external_gas_power_W": external["PGas_y"],
            "external_cool_applied": external_cool["yCooApplied_y"],
            "zero_heat_applied": external_zero["yHeaApplied_y"],
            "released_heat_applied": released["yHeaApplied_y"],
            "released_heat_reference": released["yHea_y"],
        }, indent=2))
    finally:
        close(case)


if __name__ == "__main__":
    main()
