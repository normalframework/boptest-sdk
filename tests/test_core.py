"""Regression tests for the bridge defects found in the 2026-12-01 review, plus the stepping contract.

No network, no BACnet: the HTTP session is a double and the worker thread runs inline.
"""

import json
import threading
import time
import unittest

from boptest_bridge.core import (
    BoptestClient,
    BoptestError,
    BridgeConfig,
    StepController,
    build_signals,
    observation_value,
    start_session,
)


class ObservationQuality(unittest.TestCase):
    def test_missing_and_non_finite_values_never_become_zero(self):
        for value in (None, "", "0", True, False, float("nan"), float("inf")):
            self.assertIsNone(observation_value(value))
        self.assertEqual(observation_value(0), 0.0)
        self.assertEqual(observation_value(22.5), 22.5)

    def test_a_completed_packet_must_be_consumed_before_another_step_is_due(self):
        client = type("Client", (), {"advance": lambda _s, _v: {"time": 60}})()
        controller = StepController(client, 60, True, 0, spawn=lambda fn: fn())
        controller.tick(lambda: {})
        self.assertFalse(controller.due())
        self.assertEqual(controller.seq, 1)


class Resp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self.text = text if text is not None else json.dumps(body)

    def json(self):
        if isinstance(self._body, Exception):
            raise self._body
        return self._body


class FakeSession:
    """Scripted BOPTEST. ``advance`` moves time by ``step`` unless a failure is queued."""

    def __init__(self, step=60.0, t0=0.0):
        self.step = step
        self.t = t0
        self.calls = []
        self.fail_next = []  # list of exceptions or Resp objects to return for the next advance calls

    def post(self, url, json=None, timeout=None):
        self.calls.append(("post", url, json, timeout))
        assert timeout is not None, "every call must carry a timeout"
        if "/advance/" in url:
            if self.fail_next:
                f = self.fail_next.pop(0)
                if isinstance(f, Exception):
                    raise f
                return f
            self.t += self.step
            return Resp(body={"status": 200, "message": "", "payload": {"time": self.t, "zon_T_y": 293.15 + self.t / 1e4}})
        if "/select" in url:
            return Resp(body={"testid": "t-1"})
        raise AssertionError(url)

    def put(self, url, json=None, timeout=None):
        self.calls.append(("put", url, json, timeout))
        assert timeout is not None
        return Resp(body={"status": 200, "message": "", "payload": {}})

    def get(self, url, timeout=None):
        self.calls.append(("get", url, None, timeout))
        assert timeout is not None
        return Resp(body={"status": 200, "message": "", "payload": self.step})


def inline(fn):
    fn()


def make(auto=True, step=60.0, session=None, interval_s=0.0, clock=None):
    s = session or FakeSession(step=step)
    c = BoptestClient("http://web", s, (1.0, 2.0))
    c.testid = "t-1"
    kw = {"spawn": inline, "interval_s": interval_s}
    if clock is not None:
        kw["clock"] = clock
    return s, StepController(c, step, auto, 0.0, **kw)


NO_SIGNALS = lambda: {}  # noqa: E731


class FreshestPublication(unittest.TestCase):
    def test_outcome_returned_is_the_advance_that_just_ran(self):
        s, ctrl = make()
        ctrl.tick(NO_SIGNALS)  # starts advance 1 (inline, so it finishes now)
        out = ctrl.tick(NO_SIGNALS)  # returns advance 1, starts advance 2
        self.assertEqual(out.seq, 1)
        self.assertEqual(out.sim_time, 60.0)
        self.assertEqual(out.payload["time"], 60.0)
        out = ctrl.tick(NO_SIGNALS)
        self.assertEqual((out.seq, out.sim_time), (2, 120.0))
        self.assertEqual(ctrl.sim_time, 120.0)

    def test_regression_previous_packet_is_never_published(self):
        # The old bridge published the buffered previous response: new server time 120, published 60.
        s, ctrl = make()
        seen = []
        for _ in range(4):
            out = ctrl.tick(NO_SIGNALS)
            if out:
                seen.append((out.sim_time, out.payload["time"]))
        for sim_time, payload_time in seen:
            self.assertEqual(sim_time, payload_time)
        self.assertEqual([t for t, _ in seen], [60.0, 120.0, 180.0])


class AutoAdvance(unittest.TestCase):
    def test_regression_auto_advance_false_does_not_advance(self):
        s, ctrl = make(auto=False)
        for _ in range(5):
            ctrl.tick(NO_SIGNALS)
        self.assertFalse([c for c in s.calls if "/advance/" in c[1]])

    def test_on_command_counter_steps_once_per_increase(self):
        s, ctrl = make(auto=False)
        ctrl.observe_advance_counter(None)  # relinquished
        ctrl.tick(NO_SIGNALS)
        ctrl.observe_advance_counter(1)
        ctrl.tick(NO_SIGNALS)
        ctrl.observe_advance_counter(1)  # duplicate write: no step
        ctrl.tick(NO_SIGNALS)
        ctrl.observe_advance_counter(2)
        ctrl.tick(NO_SIGNALS)
        ctrl.tick(NO_SIGNALS)
        ctrl.observe_advance_counter(0)  # reset: no step
        ctrl.tick(NO_SIGNALS)
        ctrl.observe_advance_counter(1)
        ctrl.tick(NO_SIGNALS)
        ctrl.tick(NO_SIGNALS)
        self.assertEqual(len([c for c in s.calls if "/advance/" in c[1]]), 3)
        self.assertEqual(ctrl.sim_time, 180.0)

    def test_interval_pacing(self):
        now = [0.0]
        s, ctrl = make(interval_s=60.0, clock=lambda: now[0])
        ctrl.tick(NO_SIGNALS)
        for t in (1, 30, 59.9):
            now[0] = t
            ctrl.tick(NO_SIGNALS)
        self.assertEqual(len([c for c in s.calls if "/advance/" in c[1]]), 1)
        now[0] = 60.0
        ctrl.tick(NO_SIGNALS)
        self.assertEqual(len([c for c in s.calls if "/advance/" in c[1]]), 2)

    def test_env_parsing(self):
        self.assertFalse(BridgeConfig.from_env({"AUTO_ADVANCE": "false"}).auto_advance)
        self.assertFalse(BridgeConfig.from_env({"AUTO_ADVANCE": "oncommand"}).auto_advance)
        self.assertTrue(BridgeConfig.from_env({}).auto_advance)
        with self.assertRaises(ValueError):
            BridgeConfig.from_env({"AUTO_ADVANCE": "maybe"})
        with self.assertRaises(ValueError):
            BridgeConfig.from_env({"START_TIME": "now"})
        self.assertEqual(BridgeConfig.from_env({}).step_seconds, 60.0)


class Signals(unittest.TestCase):
    KNOWN = {"a_u": {"Minimum": 0, "Maximum": 100}, "a_activate": {},
             "b_u": {"Minimum": 0, "Maximum": 100}, "b_activate": {}, "c_u": {}}

    def test_zero_override_is_sent_and_activated(self):
        sig = build_signals({"a_u": 0.0, "b_u": None}, self.KNOWN)
        self.assertEqual(sig, {"a_u": 0.0, "a_activate": 1.0, "b_activate": 0.0})

    def test_relinquish_deactivates(self):
        self.assertEqual(build_signals({"a_u": None}, self.KNOWN), {"a_activate": 0.0})

    def test_missing_activate_is_rejected(self):
        with self.assertRaises(BoptestError):
            build_signals({"c_u": 1.0}, self.KNOWN)

    def test_nonfinite_boolean_and_out_of_range_commands_are_rejected(self):
        for value in (float("nan"), float("inf"), float("-inf"), True, -0.1, 100.1):
            with self.subTest(value=value), self.assertRaises(BoptestError):
                build_signals({"a_u": value}, self.KNOWN)

    def test_input_and_activation_both_must_exist(self):
        with self.assertRaisesRegex(BoptestError, "no input a_u"):
            build_signals({"a_u": 1.0}, {"a_activate": {}})

    def test_signals_reach_the_advance_body(self):
        s, ctrl = make()
        ctrl.tick(lambda: build_signals({"a_u": 0.0}, self.KNOWN))
        body = [c[2] for c in s.calls if "/advance/" in c[1]][0]
        self.assertEqual(body, {"a_u": 0.0, "a_activate": 1.0})

    def test_out_of_range_command_faults_before_advance_and_stops_once(self):
        s, ctrl = make()
        ctrl.tick(lambda: build_signals({"a_u": 100.1}, self.KNOWN))
        self.assertEqual(ctrl.state, StepController.STATE_FAULT)
        self.assertFalse([call for call in s.calls if "/advance/" in call[1]])
        self.assertEqual(len([call for call in s.calls if call[0] == "put" and "/stop/" in call[1]]), 1)
        self.assertEqual(ctrl.cleanup_state, "stopped")


class StartSessionTests(unittest.TestCase):
    class Client:
        timeout = (2.0, 30.0)

        def __init__(self):
            self.calls = []
            self.testid = None
            self.fail_select = False
            self.fail_initialize = False
            self.init_payload = {"time": 0}
            self.step_value = 60.0
            self.scenario_result = {"time_period": {"time": 120.0}}

        def version(self):
            self.calls.append(("version",))
            return "0.9.0"

        def select(self, testcase, timeout=None):
            self.calls.append(("select", testcase, timeout))
            if self.fail_select:
                raise BoptestError("POST select timed out")
            self.testid = "fixture-test-id"

        def initialize(self, start_time, warmup_period):
            self.calls.append(("initialize", start_time, warmup_period))
            if self.fail_initialize:
                raise BoptestError("bad init")
            return self.init_payload

        def set_step(self, step):
            self.calls.append(("set_step", step))

        def get_step(self):
            self.calls.append(("get_step",))
            return self.step_value

        def set_scenario(self, scenario):
            self.calls.append(("scenario", scenario))
            return self.scenario_result

        def stop(self):
            self.calls.append(("stop",))

    def test_select_timeout_is_not_retried(self):
        client = self.Client()
        client.fail_select = True
        with self.assertRaisesRegex(BoptestError, "select timed out"):
            start_session(client, "fixture", 0, 0, 60, select_timeout_s=11)
        selects = [call for call in client.calls if call[0] == "select"]
        self.assertEqual(selects, [("select", "fixture", (2.0, 11))])
        self.assertNotIn(("stop",), client.calls)  # no test ID was returned

    def test_initialization_failure_stops_allocated_session_once(self):
        client = self.Client()
        client.fail_initialize = True
        with self.assertRaisesRegex(BoptestError, "bad init"):
            start_session(client, "fixture", 0, 0, 60)
        self.assertEqual(client.calls.count(("stop",)), 1)

    def test_missing_or_nonfinite_initialization_time_stops_once(self):
        for invalid in ({}, {"time": float("nan")}, {"time": True}):
            with self.subTest(initialization=invalid):
                client = self.Client()
                client.init_payload = invalid
                with self.assertRaisesRegex(BoptestError, "initialize did not return a finite numeric"):
                    start_session(client, "fixture", 0, 0, 60)
                self.assertEqual(client.calls.count(("stop",)), 1)

    def test_nonfinite_step_stops_once(self):
        for invalid in (float("nan"), float("inf"), True):
            with self.subTest(step=invalid):
                client = self.Client()
                client.step_value = invalid
                with self.assertRaises(BoptestError):
                    start_session(client, "fixture", 0, 0, 60)
                self.assertEqual(client.calls.count(("stop",)), 1)

    def test_scenario_initialization_snapshot_is_validated(self):
        client = self.Client()
        client.scenario_result = {"time_period": {"time": float("nan")}}
        with self.assertRaisesRegex(BoptestError, "scenario did not return a finite numeric"):
            start_session(client, "fixture", 0, 0, 60, scenario="peak_heat_day")
        self.assertEqual(client.calls.count(("stop",)), 1)

    def test_wrong_runtime_version_fails_before_select(self):
        client = self.Client()
        client.version = lambda: "0.8.0"
        with self.assertRaisesRegex(BoptestError, "does not match required 0.9.0"):
            start_session(client, "fixture", 0, 0, 60)
        self.assertFalse(any(call[0] == "select" for call in client.calls))


class Failures(unittest.TestCase):
    def _advances(self, s):
        return len([c for c in s.calls if "/advance/" in c[1]])

    def test_timeout_faults_and_is_not_retried(self):
        s = FakeSession()
        s.fail_next = [TimeoutError("read timed out")]
        _, ctrl = make(session=s)
        ctrl.tick(NO_SIGNALS)
        out = ctrl.tick(NO_SIGNALS)
        self.assertFalse(out.ok)
        self.assertEqual(ctrl.state, StepController.STATE_FAULT)
        for _ in range(3):
            ctrl.tick(NO_SIGNALS)
        self.assertEqual(self._advances(s), 1)
        self.assertEqual(len([c for c in s.calls if c[0] == "put" and "/stop/" in c[1]]), 1)
        self.assertEqual(ctrl.cleanup_state, "stopped")
        self.assertEqual(ctrl.sim_time, 0.0)  # no relabelled packet

    def test_stop_failure_is_recorded_once_and_advance_stays_faulted(self):
        class Client:
            def __init__(self):
                self.advances = 0
                self.stops = 0

            def advance(self, _signals):
                self.advances += 1
                raise TimeoutError("advance result unknown")

            def stop(self):
                self.stops += 1
                raise TimeoutError("stop timed out")

        client = Client()
        ctrl = StepController(client, 60, True, 0, spawn=inline)
        ctrl.tick(NO_SIGNALS)
        out = ctrl.tick(NO_SIGNALS)
        self.assertFalse(out.ok)
        self.assertEqual(ctrl.state, StepController.STATE_FAULT)
        self.assertEqual(ctrl.cleanup_state, "failed")
        self.assertIn("stop timed out", ctrl.cleanup_error)
        for _ in range(3):
            ctrl.tick(NO_SIGNALS)
        self.assertEqual((client.advances, client.stops), (1, 1))

    def test_fault_cleanup_is_async_and_does_not_block_tick(self):
        advance_done = threading.Event()
        stop_entered = threading.Event()
        finish_stop = threading.Event()

        class Client:
            def __init__(self):
                self.advances = 0
                self.stops = 0

            def advance(self, _signals):
                self.advances += 1
                advance_done.set()
                return {"time": 0.0}  # completed response with an invalid cadence

            def stop(self):
                self.stops += 1
                stop_entered.set()
                finish_stop.wait(2.0)

        client = Client()

        def threaded_spawn(fn):
            threading.Thread(target=fn, daemon=True).start()

        ctrl = StepController(client, 60, True, 0, spawn=threaded_spawn)
        ctrl.tick(NO_SIGNALS)
        self.assertTrue(advance_done.wait(1.0))
        began = time.monotonic()
        outcome = ctrl.tick(NO_SIGNALS)
        elapsed = time.monotonic() - began
        self.assertFalse(outcome.ok)
        self.assertLess(elapsed, 0.2)
        self.assertEqual(ctrl.state, StepController.STATE_FAULT)
        self.assertTrue(stop_entered.wait(1.0))
        self.assertEqual(ctrl.cleanup_state, "pending")
        for _ in range(3):
            ctrl.tick(NO_SIGNALS)
        self.assertEqual((client.advances, client.stops), (1, 1))
        finish_stop.set()
        deadline = time.monotonic() + 1.0
        while ctrl.cleanup_state == "pending" and time.monotonic() < deadline:
            time.sleep(0.005)
        self.assertEqual(ctrl.cleanup_state, "stopped")

    def test_http_error_faults(self):
        s = FakeSession()
        s.fail_next = [Resp(500, text="boom")]
        _, ctrl = make(session=s)
        ctrl.tick(NO_SIGNALS)
        out = ctrl.tick(NO_SIGNALS)
        self.assertIn("HTTP 500", out.error)
        self.assertEqual(ctrl.state, StepController.STATE_FAULT)

    def test_bad_json_faults(self):
        s = FakeSession()
        s.fail_next = [Resp(200, body=ValueError("no json"), text="<html>")]
        _, ctrl = make(session=s)
        ctrl.tick(NO_SIGNALS)
        out = ctrl.tick(NO_SIGNALS)
        self.assertIn("not JSON", out.error)

    def test_payload_status_error_faults(self):
        s = FakeSession()
        s.fail_next = [Resp(200, body={"status": 400, "message": "bad input", "payload": None})]
        _, ctrl = make(session=s)
        ctrl.tick(NO_SIGNALS)
        out = ctrl.tick(NO_SIGNALS)
        self.assertIn("bad input", out.error)

    def test_wrong_time_delta_faults(self):
        s = FakeSession(step=30.0)  # server steps 30 s but the bridge was told 60 s
        c = BoptestClient("http://web", s, (1.0, 2.0))
        c.testid = "t-1"
        ctrl = StepController(c, 60.0, True, 0.0, spawn=inline)
        ctrl.tick(NO_SIGNALS)
        out = ctrl.tick(NO_SIGNALS)
        self.assertFalse(out.ok)
        self.assertIn("expected 60.000", out.error)
        self.assertEqual(ctrl.sim_time, 0.0)

    def test_only_one_advance_in_flight(self):
        s = FakeSession()
        pending = []
        c = BoptestClient("http://web", s, (1.0, 2.0))
        c.testid = "t-1"
        ctrl = StepController(c, 60.0, True, 0.0, spawn=pending.append)
        ctrl.tick(NO_SIGNALS)
        ctrl.tick(NO_SIGNALS)
        ctrl.tick(NO_SIGNALS)
        self.assertEqual(len(pending), 1)
        self.assertTrue(ctrl.in_flight)
        pending.pop()()
        out = ctrl.tick(NO_SIGNALS)
        self.assertEqual(out.sim_time, 60.0)

    def test_stop_calls_stop_and_halts(self):
        s, ctrl = make()
        ctrl.stop()
        ctrl.tick(NO_SIGNALS)
        self.assertEqual(self._advances(s), 0)
        self.assertTrue(any("/stop/" in c[1] for c in s.calls))
        self.assertEqual(ctrl.state, StepController.STATE_STOPPED)


if __name__ == "__main__":
    unittest.main()
