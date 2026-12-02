"""Pure-Python core of the BOPTEST bridge.

Nothing here imports bacpypes, so it can be unit tested without opening a BACnet port or a network connection.

Behaviour the bridge guarantees (each has a regression test in tests/test_core.py):

* The values published after an advance are the values that advance returned (no one-interval lag).
* ``AUTO_ADVANCE=false`` advances only on an explicit request: an increase of the ``advance`` command counter.
* Every HTTP call has a bounded (connect, read) timeout. A failed or timed-out advance is never retried blindly:
  the controller enters ``fault`` and stops advancing, because the server may or may not have applied that step.
* Each successful advance must move simulation time by exactly the configured step. Any other delta is a fault.
* Zero-valued overrides are sent with ``<name>_activate = 1``; a relinquished input is sent with ``_activate = 0``.
"""

from __future__ import annotations

import dataclasses
import json
import math
import threading
import time
from typing import Any, Callable, Dict, Mapping, Optional, Tuple

TIME_KEY = "time"
BOPTEST_VERSION = "0.9.0"


class BoptestError(RuntimeError):
    """An HTTP, payload or protocol failure talking to BOPTEST."""


def observation_value(value: Any) -> Optional[float]:
    """Missing or non-numeric observations cannot be interpreted as measured zero."""
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    return float(value)


def _parse_bool(value: Optional[str], default: bool) -> bool:
    if value is None or value == "":
        return default
    v = str(value).strip().lower()
    if v in ("1", "true", "yes", "on"):
        return True
    if v in ("0", "false", "no", "off", "oncommand", "on-command", "on_command"):
        return False
    raise ValueError("unrecognised boolean value: %r" % (value,))


@dataclasses.dataclass(frozen=True)
class BridgeConfig:
    base_url: str = "http://web"
    testcase: str = "bestest_air"
    step_seconds: float = 60.0
    app_interval_ms: int = 60000
    start_time: float = 0.0
    warmup_period: float = 0.0
    scenario: str = ""
    auto_advance: bool = True
    connect_timeout_s: float = 5.0
    read_timeout_s: float = 30.0
    select_timeout_s: float = 600.0
    poll_ms: int = 250

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> "BridgeConfig":
        start = env.get("START_TIME", "0")
        if start.strip().lower() == "now":
            raise ValueError(
                "START_TIME=now is no longer supported: BOPTEST time is seconds from the start of the model year. "
                "Set an explicit START_TIME or a SCENARIO."
            )
        return cls(
            base_url=env.get("BOPTEST_SERVER", cls.base_url).rstrip("/"),
            testcase=env.get("TESTCASE", cls.testcase),
            step_seconds=float(env.get("STEP_SIZE", cls.step_seconds)),
            app_interval_ms=int(env.get("APP_INTERVAL", cls.app_interval_ms)),
            start_time=float(start),
            warmup_period=float(env.get("WARMUP_PERIOD", cls.warmup_period)),
            scenario=env.get("SCENARIO", ""),
            auto_advance=_parse_bool(env.get("AUTO_ADVANCE"), True),
            connect_timeout_s=float(env.get("HTTP_CONNECT_TIMEOUT", cls.connect_timeout_s)),
            read_timeout_s=float(env.get("HTTP_READ_TIMEOUT", cls.read_timeout_s)),
            select_timeout_s=float(env.get("SELECT_TIMEOUT", cls.select_timeout_s)),
            poll_ms=int(env.get("POLL_MS", cls.poll_ms)),
        )


class BoptestClient:
    """Thin BOPTEST REST client. ``session`` is a requests.Session or a test double with the same methods."""

    def __init__(self, base_url: str, session: Any, timeout: Tuple[float, float]):
        self.base_url = base_url.rstrip("/")
        self.session = session
        self.timeout = timeout
        self.testid: Optional[str] = None

    def _call(self, method: str, path: str, body: Optional[dict] = None, timeout=None) -> Any:
        url = "%s/%s" % (self.base_url, path.lstrip("/"))
        try:
            fn = getattr(self.session, method)
            kwargs = {"timeout": timeout or self.timeout}
            if body is not None:
                kwargs["json"] = body
            resp = fn(url, **kwargs)
        except Exception as exc:  # requests raises many types; all are failures of this call
            raise BoptestError("%s %s failed: %s: %s" % (method.upper(), path, type(exc).__name__, exc)) from exc
        status = getattr(resp, "status_code", None)
        if status != 200:
            text = getattr(resp, "text", "")
            raise BoptestError("%s %s returned HTTP %s: %s" % (method.upper(), path, status, str(text)[:300]))
        try:
            data = resp.json()
        except (ValueError, json.JSONDecodeError) as exc:
            raise BoptestError("%s %s returned a body that is not JSON" % (method.upper(), path)) from exc
        return data

    def _payload(self, method: str, path: str, body: Optional[dict] = None, timeout=None) -> Any:
        data = self._call(method, path, body, timeout)
        if not isinstance(data, dict) or "payload" not in data:
            raise BoptestError("%s %s: response has no payload" % (method.upper(), path))
        st = data.get("status", 200)
        if st != 200:
            raise BoptestError("%s %s: status %s: %s" % (method.upper(), path, st, data.get("message", "")))
        return data["payload"]

    def select(self, testcase: str, timeout: Optional[Tuple[float, float]] = None) -> str:
        # A select waits for a free worker; with one worker that can take as long as a running test lasts.
        data = self._call("post", "testcases/%s/select" % testcase, timeout=timeout)
        testid = data.get("testid") if isinstance(data, dict) else None
        if not testid:
            raise BoptestError("select %s: no testid in response" % testcase)
        self.testid = str(testid)
        return self.testid

    def version(self) -> str:
        """Return the version reported by the connected BOPTEST server."""
        payload = self._payload("get", "version")
        if not isinstance(payload, dict) or not isinstance(payload.get("version"), str):
            raise BoptestError("GET version: payload has no version string")
        return payload["version"]

    def initialize(self, start_time: float, warmup_period: float, timeout: Optional[Tuple[float, float]] = None) -> dict:
        return self._payload("put", "initialize/%s" % self.testid,
                             {"start_time": start_time, "warmup_period": warmup_period},
                             timeout=timeout or (self.timeout[0], max(self.timeout[1], 600.0)))

    def set_step(self, step: float) -> Any:
        return self._payload("put", "step/%s" % self.testid, {"step": step})

    def get_step(self) -> float:
        value = self._payload("get", "step/%s" % self.testid)
        if observation_value(value) is None:
            raise BoptestError("GET step returned a non-finite numeric value")
        return float(value)

    def set_scenario(self, time_period: str) -> Any:
        return self._payload("put", "scenario/%s" % self.testid, {"time_period": time_period},
                             timeout=(self.timeout[0], max(self.timeout[1], 600.0)))

    def inputs(self) -> dict:
        return self._payload("get", "inputs/%s" % self.testid)

    def measurements(self) -> dict:
        return self._payload("get", "measurements/%s" % self.testid)

    def name(self) -> str:
        return str(self._payload("get", "name/%s" % self.testid)["name"])

    def advance(self, signals: Mapping[str, float]) -> dict:
        return self._payload("post", "advance/%s" % self.testid, dict(signals))

    def stop(self) -> Any:
        """PUT /stop answers 200 with a plain-text body, not JSON."""
        if not self.testid:
            return None
        url = "%s/stop/%s" % (self.base_url, self.testid)
        try:
            resp = self.session.put(url, timeout=self.timeout)
        except Exception as exc:
            raise BoptestError("PUT stop failed: %s: %s" % (type(exc).__name__, exc)) from exc
        if getattr(resp, "status_code", None) != 200:
            raise BoptestError("PUT stop returned HTTP %s" % getattr(resp, "status_code", None))
        text = getattr(resp, "text", "")
        self.testid = None
        return text


def start_session(client: BoptestClient, testcase: str, start_time: float, warmup_period: float,
                  step_seconds: float, scenario: str = "", select_timeout_s: float = 600.0,
                  expected_version: str = BOPTEST_VERSION) -> dict:
    """Select and configure one upstream session; never retry the allocating select request.

    Once a test ID is known, any setup failure attempts one stop and preserves the original failure. If the select
    response itself is lost, no test ID is available for cleanup, so the caller must not select again blindly.
    """
    actual_version = client.version()
    if actual_version != expected_version:
        raise BoptestError("BOPTEST version %s does not match required %s" % (actual_version, expected_version))
    client.select(testcase, timeout=(client.timeout[0], select_timeout_s))
    try:
        init = client.initialize(start_time, warmup_period)
        _require_init_time(init, "initialize")
        client.set_step(step_seconds)
        got = client.get_step()
        if observation_value(got) is None or abs(got - step_seconds) > 1e-6:
            raise BoptestError("step is %s s after setting %s s" % (got, step_seconds))
        if scenario:
            scenario_result = client.set_scenario(scenario)
            init = scenario_result.get("time_period") if isinstance(scenario_result, dict) else None
            _require_init_time(init, "scenario")
        return init
    except Exception as exc:
        try:
            client.stop()
        except Exception as cleanup:
            raise BoptestError("startup failed: %s; cleanup failed: %s" % (exc, cleanup)) from exc
        raise


def _require_init_time(payload: Any, source: str) -> None:
    if not isinstance(payload, dict) or observation_value(payload.get("time")) is None:
        raise BoptestError("%s did not return a finite numeric initialization time" % source)


def activation_name(input_name: str) -> str:
    if not input_name.endswith("_u"):
        raise ValueError("BOPTEST input %r does not end in _u" % input_name)
    return input_name[:-2] + "_activate"


def build_signals(overrides: Mapping[str, Optional[float]], known_inputs: Mapping[str, Any]) -> Dict[str, float]:
    """Build the advance body.

    ``overrides`` maps each bridged ``*_u`` input to its commanded value, or ``None`` when no BACnet priority holds
    it. Every bridged input gets an explicit ``_activate``: 1 with its value when commanded (including 0.0), else 0.
    Inputs whose ``_activate`` signal the model does not declare are rejected rather than guessed.
    """
    signals: Dict[str, float] = {}
    for name, value in overrides.items():
        act = activation_name(name)
        if name not in known_inputs:
            raise BoptestError("model declares no input %s" % name)
        if act not in known_inputs:
            raise BoptestError("model declares no %s for %s" % (act, name))
        if value is None:
            signals[act] = 0.0
        else:
            if observation_value(value) is None:
                raise BoptestError("command for %s is not a finite numeric value" % name)
            numeric = float(value)
            meta = known_inputs[name]
            if isinstance(meta, Mapping):
                for field, predicate in (("Minimum", lambda x: numeric < x), ("Maximum", lambda x: numeric > x)):
                    bound = meta.get(field)
                    if bound is None:
                        continue
                    if observation_value(bound) is None:
                        raise BoptestError("model declares invalid %s for %s" % (field, name))
                    if predicate(float(bound)):
                        raise BoptestError("command %.9g for %s is outside model %s %.9g" %
                                           (numeric, name, field, float(bound)))
            signals[name] = numeric
            signals[act] = 1.0
    return signals


@dataclasses.dataclass
class AdvanceOutcome:
    seq: int
    ok: bool
    sim_time: Optional[float]
    payload: Optional[dict]
    latency_s: float
    error: Optional[str] = None
    requested_at: float = 0.0


class StepController:
    """Owns the BOPTEST session's time. One advance in flight at a time, run on a worker thread.

    The BACnet side calls :meth:`tick` on its loop. ``tick`` never blocks on HTTP: it starts an advance on a worker
    thread when one is due and returns any completed outcome, which the caller publishes immediately.
    """

    STATE_RUNNING = "running"
    STATE_FAULT = "fault"
    STATE_STOPPED = "stopped"

    def __init__(self, client: BoptestClient, step_seconds: float, auto_advance: bool, initial_time: float,
                 clock: Callable[[], float] = time.monotonic, spawn: Optional[Callable[[Callable[[], None]], Any]] = None,
                 tolerance_s: float = 1e-3, interval_s: float = 0.0):
        self.client = client
        self.step_seconds = float(step_seconds)
        self.auto_advance = auto_advance
        self.sim_time = float(initial_time)
        self.clock = clock
        self.tolerance_s = tolerance_s
        self.interval_s = float(interval_s)
        self._next_due = clock()
        self.state = self.STATE_RUNNING
        self.last_error: Optional[str] = None
        self.seq = 0
        self.ok_steps = 0
        self.failed_steps = 0
        self._spawn = spawn or (lambda fn: threading.Thread(target=fn, name="boptest-advance", daemon=True).start())
        self._lock = threading.Lock()
        self._in_flight = False
        self._done: Optional[AdvanceOutcome] = None
        self._last_counter: Optional[float] = None
        self._pending_command = False
        self._cleanup_lock = threading.Lock()
        self._cleanup_started = False
        self.cleanup_state = "not_requested"
        self.cleanup_error: Optional[str] = None

    # --- advance requests -------------------------------------------------------------------------------------
    def observe_advance_counter(self, value: Optional[float]) -> None:
        """On-command mode: a strictly larger counter requests exactly one step; equal or lower values do nothing.

        Writing 0 resets the counter without stepping (the upstream proxy's convention)."""
        if value is None:
            return
        if self._last_counter is None:
            self._last_counter = float(value)
            if float(value) > 0:
                self._pending_command = True
            return
        if float(value) > self._last_counter:
            self._pending_command = True
        self._last_counter = float(value)

    def due(self) -> bool:
        if self.state != self.STATE_RUNNING or self._in_flight or self._done is not None:
            return False
        if self.auto_advance:
            return self.clock() >= self._next_due
        return self._pending_command

    def tick(self, signals_fn: Callable[[], Mapping[str, float]]) -> Optional[AdvanceOutcome]:
        """Start an advance if one is due; return a completed outcome if one finished since the last tick."""
        outcome = self._take_done()
        if outcome is not None:
            self._apply(outcome)
        if self.due():
            try:
                signals = dict(signals_fn())
            except Exception as exc:  # a mapping problem is a configuration fault, not a transient
                self._fault("building signals failed: %s" % exc)
                return outcome
            self._pending_command = False
            self._start(signals)
        return outcome

    def _start(self, signals: Dict[str, float]) -> None:
        with self._lock:
            self._in_flight = True
            self.seq += 1
            seq = self.seq
        requested_at = self.clock()
        # Pace from the start of the previous advance, so a slow advance does not add its duration to the period.
        self._next_due = max(self._next_due + self.interval_s, requested_at) if self.interval_s else requested_at

        def run() -> None:
            t0 = self.clock()
            try:
                payload = self.client.advance(signals)
                sim_time = payload.get(TIME_KEY) if isinstance(payload, dict) else None
                if observation_value(sim_time) is None:
                    raise BoptestError("advance payload has no %r" % TIME_KEY)
                result = AdvanceOutcome(seq, True, float(sim_time), payload, self.clock() - t0, None, requested_at)
            except Exception as exc:
                result = AdvanceOutcome(seq, False, None, None, self.clock() - t0, str(exc), requested_at)
            with self._lock:
                self._done = result
                self._in_flight = False

        self._spawn(run)

    def _take_done(self) -> Optional[AdvanceOutcome]:
        with self._lock:
            out, self._done = self._done, None
        return out

    def _apply(self, outcome: AdvanceOutcome) -> None:
        if not outcome.ok:
            self.failed_steps += 1
            # The server may or may not have applied the step: stop advancing instead of retrying blindly.
            self._fault("advance %d failed; not retried: %s" % (outcome.seq, outcome.error))
            return
        delta = outcome.sim_time - self.sim_time
        if abs(delta - self.step_seconds) > self.tolerance_s:
            self.failed_steps += 1
            outcome.ok = False
            outcome.error = "simulation time moved %.3f s, expected %.3f s" % (delta, self.step_seconds)
            self._fault("advance %d: %s" % (outcome.seq, outcome.error))
            return
        self.sim_time = outcome.sim_time
        self.ok_steps += 1

    def _fault(self, message: str) -> None:
        self.state = self.STATE_FAULT
        self.last_error = message
        self._schedule_cleanup()

    def _schedule_cleanup(self) -> None:
        with self._cleanup_lock:
            if self._cleanup_started:
                return
            self._cleanup_started = True
            self.cleanup_state = "pending"

        def cleanup() -> None:
            try:
                self.client.stop()
            except Exception as exc:
                with self._cleanup_lock:
                    self.cleanup_state = "failed"
                    self.cleanup_error = str(exc)
            else:
                with self._cleanup_lock:
                    self.cleanup_state = "stopped"
                    self.cleanup_error = None

        try:
            self._spawn(cleanup)
        except Exception as exc:
            with self._cleanup_lock:
                self.cleanup_state = "failed"
                self.cleanup_error = "could not schedule BOPTEST stop: %s" % exc

    def stop(self) -> None:
        if self.state != self.STATE_FAULT:
            self.state = self.STATE_STOPPED
        with self._cleanup_lock:
            if self._cleanup_started:
                return
            self._cleanup_started = True
            self.cleanup_state = "pending"
        try:
            self.client.stop()
        except Exception as exc:
            self.cleanup_state = "failed"
            self.cleanup_error = str(exc)
            if self.state != self.STATE_FAULT:
                self.last_error = "stop failed: %s" % exc
        else:
            self.cleanup_state = "stopped"
            self.cleanup_error = None

    @property
    def in_flight(self) -> bool:
        with self._lock:
            return self._in_flight


STATUS_CODES = {StepController.STATE_RUNNING: 0, StepController.STATE_FAULT: 1, StepController.STATE_STOPPED: 2}
