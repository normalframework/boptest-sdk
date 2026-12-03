import importlib.util
from pathlib import Path
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "examples" / "single-zone" / "run.py"
SPEC = importlib.util.spec_from_file_location("single_zone_run", SCRIPT)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


class FakeBoptest:
    def __init__(self, initial_setpoint=288.15, physical_response=True):
        self.testid = None
        self.time = 0.0
        self.setpoint = initial_setpoint
        self.activate = 0
        self.initial_setpoint = initial_setpoint
        self.physical_response = physical_response
        self.temperature = 293.15
        self.held_ever = False
        self.calls = []

    def start(self, testcase, start_time, step_s):
        self.testid = "fake"
        self.time = start_time
        self.calls.append(("start", testcase, start_time, step_s))
        return {"time": self.time, "zon_reaTRooAir_y": self.temperature,
                "con_oveTSetHea_u": self.initial_setpoint, "con_oveTSetHea_activate": 0}

    def payload(self, method, path, body=None, timeout_s=None):
        self.calls.append((method, path, body))
        if path == "version":
            return {"version": "0.9.0"}
        if path == "inputs/fake":
            return {"con_oveTSetHea_u": {"Minimum": 278.15, "Maximum": 308.15, "Unit": "K"}}
        if path == "measurements/fake":
            return {key: {} for key in ("zon_reaTRooAir_y", "fcu_reaPCoo_y", "fcu_reaPHea_y")}
        if path.startswith("advance/"):
            if "con_oveTSetHea_activate" in body:
                self.activate = body["con_oveTSetHea_activate"]
                self.held_ever = self.held_ever or bool(self.activate)
            if "con_oveTSetHea_u" in body:
                self.setpoint = body["con_oveTSetHea_u"]
            if not self.activate:
                self.setpoint = self.initial_setpoint
            if self.physical_response and self.activate:
                self.temperature += 0.3
            elif self.physical_response and self.held_ever:
                self.temperature -= 0.2
            self.time += 60
            return {"time": self.time, "zon_reaTRooAir_y": self.temperature,
                    "con_oveTSetHea_u": self.setpoint,
                    "con_oveTSetHea_activate": self.activate,
                    "fcu_reaPCoo_y": 100.0,
                    "fcu_reaPHea_y": 500.0 if self.activate and self.physical_response else 0.0}
        raise AssertionError(path)

    def stop(self):
        self.calls.append(("stop",))
        self.testid = None


class SingleZoneExampleTests(unittest.TestCase):
    def test_runs_bounded_hold_and_release_and_integrates_measured_power(self):
        client = FakeBoptest()
        result = module.run_example(client, minutes=12, step_s=60)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["simulation_time_end_s"], 720)
        self.assertEqual(result["steps"], {"baseline": 2, "held": 4, "released": 6})
        self.assertEqual(result["released_input_echo"], result["initial_input_echo"])
        self.assertEqual(result["physical_response_checks"], {
            "held_heating_power_above_100W": True,
            "held_temperature_rise_at_least_0_5K": True,
            "release_activation_and_echo_restored": True,
            "release_temperature_fall_at_least_0_25K": True,
        })
        self.assertAlmostEqual(result["measured_energy_kWh"]["cooling_electricity"], 0.02)
        holds = [call for call in client.calls if len(call) == 3 and call[1] == "advance/fake"
                 and call[2].get("con_oveTSetHea_activate") == 1.0]
        releases = [call for call in client.calls if len(call) == 3 and call[1] == "advance/fake"
                    and call[2].get("con_oveTSetHea_activate") == 0.0]
        self.assertEqual(len(holds), 4)
        self.assertEqual(len(releases), 6)
        self.assertEqual(client.calls[-1], ("stop",))

    def test_rejects_command_outside_discovered_bounds_and_stops(self):
        client = FakeBoptest()
        with self.assertRaisesRegex(ValueError, "outside"):
            module.run_example(client, minutes=12, heating_setpoint_K=310.0)
        self.assertEqual(client.calls[-1], ("stop",))

    def test_requires_whole_minute_partition(self):
        with self.assertRaisesRegex(ValueError, "divisible by 3"):
            module.run_example(FakeBoptest(), minutes=10)

    def test_constant_temperature_and_zero_heat_fail_physical_response(self):
        result = module.run_example(FakeBoptest(physical_response=False), minutes=12)
        self.assertEqual(result["status"], "FAIL")
        self.assertFalse(result["physical_response_checks"]["held_heating_power_above_100W"])
        self.assertFalse(result["physical_response_checks"]["held_temperature_rise_at_least_0_5K"])

    def test_invalid_time_and_command_types_fail_before_allocation(self):
        for arguments in ({"start_time": "now"}, {"start_time": True}, {"start_time": float("nan")},
                          {"step_s": 30}, {"heating_setpoint_K": False}, {"minutes": 3}):
            with self.subTest(arguments=arguments):
                client = FakeBoptest()
                with self.assertRaises(ValueError):
                    module.run_example(client, **arguments)
                self.assertEqual(client.calls, [])

    def test_wrong_runtime_version_is_rejected_before_allocation(self):
        class WrongVersion(FakeBoptest):
            def payload(self, method, path, body=None, timeout_s=None):
                if path == "version":
                    return {"version": "0.8.0"}
                return super().payload(method, path, body, timeout_s)

        client = WrongVersion()
        with self.assertRaisesRegex(module.BoptestHTTPError, "expected BOPTEST"):
            module.run_example(client)
        self.assertIsNone(client.testid)

    def test_cleanup_failure_preserves_original_failure(self):
        class BadCleanup(FakeBoptest):
            def stop(self):
                raise RuntimeError("stop failed")

        with self.assertRaisesRegex(module.BoptestHTTPError, "outside.*cleanup failed: stop failed"):
            module.run_example(BadCleanup(), minutes=12, heating_setpoint_K=400)


if __name__ == "__main__":
    unittest.main()
