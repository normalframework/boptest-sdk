#!/usr/bin/env python3
"""Qualify a running BOPTEST service through the bridge core (boptest_bridge.core), not by raw requests alone.

Checks, per test case: version, select, initialize, 60 s step set/verified, input/measurement discovery, repeated
advances with verified time deltas, latency percentiles, an optional zero-valued override and its release, a bounded
timeout that must fault without a retry, orderly stop and repeated select/stop cleanup. Optional determinism check
runs the same no-override window twice and compares every measurement.

Standard library only (urllib); writes one JSON report per test case to --out.

  python tools/qualify.py --url http://127.0.0.1:18080 --testcase bestest_air --steps 60 --out qualification-out
"""

import argparse
import json
import math
import os
import platform
import statistics
import sys
import time
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from boptest_bridge.core import BoptestClient, BoptestError, StepController, build_signals  # noqa: E402


class _Resp:
    def __init__(self, status, body):
        self.status_code = status
        self.text = body.decode("utf-8", "replace")

    def json(self):
        return json.loads(self.text)


class UrllibSession:
    """The subset of requests.Session the bridge uses, on urllib, honouring (connect, read) timeouts."""

    def _do(self, method, url, json_body=None, timeout=None):
        data = None
        headers = {}
        if json_body is not None:
            data = json.dumps(json_body).encode()
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        t = timeout[1] if isinstance(timeout, tuple) else timeout
        try:
            with urllib.request.urlopen(req, timeout=t) as r:
                return _Resp(r.status, r.read())
        except urllib.error.HTTPError as e:
            return _Resp(e.code, e.read())

    def get(self, url, timeout=None):
        return self._do("GET", url, None, timeout)

    def post(self, url, json=None, timeout=None):
        return self._do("POST", url, json, timeout)

    def put(self, url, json=None, timeout=None):
        return self._do("PUT", url, json, timeout)


def inline(fn):
    fn()


def pct(values, p):
    if not values:
        return None
    s = sorted(values)
    k = max(0, min(len(s) - 1, int(math.ceil(p / 100.0 * len(s))) - 1))
    return round(s[k] * 1000.0, 1)


def stats(lat):
    return {"n": len(lat), "p50_ms": pct(lat, 50), "p95_ms": pct(lat, 95), "p99_ms": pct(lat, 99),
            "max_ms": round(max(lat) * 1000.0, 1) if lat else None,
            "mean_ms": round(statistics.mean(lat) * 1000.0, 1) if lat else None}


def session(url, testcase, start, warmup, step, timeout=(5.0, 120.0)):
    c = BoptestClient(url, UrllibSession(), timeout)
    t0 = time.monotonic()
    c.select(testcase, timeout=(5.0, 900.0))
    t_sel = time.monotonic() - t0
    t0 = time.monotonic()
    try:
        init = c.initialize(start, warmup)
        t_init = time.monotonic() - t0
        c.set_step(step)
        got = c.get_step()
        if not math.isfinite(got) or abs(got - step) > 1e-6:
            raise BoptestError("step %s after setting %s" % (got, step))
    except Exception as exc:
        try:
            c.stop()
        except Exception as cleanup:
            raise BoptestError("startup failed: %s; cleanup failed: %s" % (exc, cleanup)) from exc
        raise
    return c, init, {"select_s": round(t_sel, 2), "initialize_s": round(t_init, 2), "step_verified_s": got}


def run_steps(c, init, step, n, signals_fn=lambda: {}, record=None):
    ctrl = StepController(c, step, True, float(init.get("time", 0.0)), spawn=inline)
    lat, rows = [], []
    for _ in range(n):
        ctrl.tick(signals_fn)
        out = ctrl._take_done()  # inline spawn: the advance started by tick() has already finished
        if out is None:
            break
        ctrl._apply(out)
        if not out.ok:
            return ctrl, lat, rows, out.error
        lat.append(out.latency_s)
        if record is not None:
            rows.append({k: out.payload.get(k) for k in (record or out.payload.keys())} if record else out.payload)
    return ctrl, lat, rows, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--testcase", required=True)
    ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--warmup", type=float, default=0.0)
    ap.add_argument("--step", type=float, default=60.0)
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--override", help="input_u=value to hold for --override-steps, then release")
    ap.add_argument("--observe", default="", help="comma list of measurements to record around the override")
    ap.add_argument("--override-steps", type=int, default=10)
    ap.add_argument("--determinism-steps", type=int, default=0, help="run this no-override window twice and compare")
    ap.add_argument("--sessions", type=int, default=3, help="repeated select/stop cleanup cycles")
    ap.add_argument("--out", default="qualification-out")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    url = a.url.rstrip("/")
    rep = {"testcase": a.testcase, "url_scope": "localhost", "started_wall": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
           "host": {"platform": platform.platform(), "machine": platform.machine(), "cpus": os.cpu_count(),
                    "python": platform.python_version()},
           "checks": {}, "failed": []}

    def check(name, ok, **detail):
        rep["checks"][name] = dict(ok=bool(ok), **detail)
        if not ok:
            rep["failed"].append(name)
        print("%-28s %s %s" % (name, "PASS" if ok else "FAIL", json.dumps(detail)[:300]), flush=True)

    s = UrllibSession()
    v = s.get(url + "/version", timeout=10)
    check("version", v.status_code == 200, body=v.json() if v.status_code == 200 else v.text[:200])

    c, init, timing = session(url, a.testcase, a.start, a.warmup, a.step)
    try:
        return _body(a, url, rep, check, c, init, timing)
    finally:
        # A session left running holds a worker until BOPTEST_TIMEOUT; always stop it.
        try:
            c.stop()
        except BoptestError:
            pass


def _body(a, url, rep, check, c, init, timing):
    check("select_initialize_step", True, testid_present=bool(c.testid), init_time=init.get("time"), **timing)
    inputs, meas = c.inputs(), c.measurements()
    check("discovery", len(inputs) > 0 and len(meas) > 0, inputs=len(inputs), measurements=len(meas),
          model_name=c.name())
    with open(os.path.join(a.out, "%s-points.json" % a.testcase), "w") as fh:
        json.dump({"inputs": inputs, "measurements": meas}, fh, indent=1, sort_keys=True)

    t0 = time.monotonic()
    ctrl, lat, _, err = run_steps(c, init, a.step, a.steps)
    wall = time.monotonic() - t0
    check("baseline_advances", err is None and ctrl.ok_steps == a.steps, ok_steps=ctrl.ok_steps,
          sim_time=ctrl.sim_time, error=err, wall_s=round(wall, 2),
          speedup=round(ctrl.ok_steps * a.step / wall, 1) if wall else None, latency=stats(lat))

    if a.override:
        name, val = a.override.split("=", 1)
        obs = [x for x in a.observe.split(",") if x]
        held = {name: float(val)}
        def sig_on():
            return build_signals(held, inputs)
        def sig_off():
            return build_signals({name: None}, inputs)
        ctrl2, _, on_rows, err1 = run_steps(c, {"time": ctrl.sim_time}, a.step, a.override_steps, sig_on, record=obs)
        ctrl3, _, off_rows, err2 = run_steps(c, {"time": ctrl2.sim_time}, a.step, a.override_steps, sig_off, record=obs)
        ok = err1 is None and err2 is None and ctrl2.ok_steps == a.override_steps and ctrl3.ok_steps == a.override_steps
        check("override_and_release", ok, input=name, value=float(val), error=err1 or err2,
              held_last=on_rows[-1] if on_rows else None, released_last=off_rows[-1] if off_rows else None,
              held_first=on_rows[0] if on_rows else None, released_first=off_rows[0] if off_rows else None)
        with open(os.path.join(a.out, "%s-override.json" % a.testcase), "w") as fh:
            json.dump({"held": on_rows, "released": off_rows}, fh, indent=1)
        last = ctrl3.sim_time
    else:
        last = ctrl.sim_time

    # A fast real model need not exceed 1 ms. Inject a controlled slow HTTP endpoint instead;
    # it owns no BOPTEST session and cannot advance the live model after an ambiguous timeout.
    class SlowResponse(BaseHTTPRequestHandler):
        def do_POST(self):
            time.sleep(0.1)
            try:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps({"status": 200, "payload": {"time": last + a.step}}).encode())
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # expected after the client timeout

        def log_message(self, *_args):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), SlowResponse) as injected:
        threading.Thread(target=injected.serve_forever, daemon=True).start()
        tc = BoptestClient("http://127.0.0.1:%d" % injected.server_port, UrllibSession(), (1.0, 0.01))
        tc.testid = "injected-delay-only"
        tctrl = StepController(tc, a.step, True, last, spawn=inline)
        try:
            tctrl.tick(lambda: {})
            tctrl.tick(lambda: {})
            tctrl.tick(lambda: {})
        finally:
            injected.shutdown()
    check("timeout_faults_without_retry", tctrl.state == StepController.STATE_FAULT and tctrl.seq == 1,
          state=tctrl.state, advances_attempted=tctrl.seq, injected_delay_ms=100,
          endpoint="isolated local HTTP fault injector; live model not advanced",
          error=(tctrl.last_error or "")[:160])
    r = c.stop()
    check("stop", r is not None, testid_stopped=True)

    if a.determinism_steps:
        runs = []
        for _ in range(2):
            cd, initd, _ = session(url, a.testcase, a.start, a.warmup, a.step)
            ctrld, latd, rows, errd = run_steps(cd, initd, a.step, a.determinism_steps, record=[])
            cd.stop()
            runs.append((rows, errd, latd))
        diffs = 0
        maxabs = 0.0
        for r1, r2 in zip(runs[0][0], runs[1][0]):
            for k, v1 in r1.items():
                v2 = r2.get(k)
                if isinstance(v1, (int, float)) and isinstance(v2, (int, float)):
                    d = abs(v1 - v2)
                    if d > 0:
                        diffs += 1
                        maxabs = max(maxabs, d)
        same_len = len(runs[0][0]) == len(runs[1][0]) == a.determinism_steps
        check("determinism", same_len and diffs == 0 and not runs[0][1] and not runs[1][1],
              steps=a.determinism_steps, differing_values=diffs, max_abs_diff=maxabs,
              latency_run1=stats(runs[0][2]), latency_run2=stats(runs[1][2]))
        with open(os.path.join(a.out, "%s-day.json" % a.testcase), "w") as fh:
            json.dump(runs[0][0], fh)

    ok_cycles = 0
    for _ in range(a.sessions):
        try:
            cs, _, _ = session(url, a.testcase, a.start, a.warmup, a.step)
            cs.stop()
            ok_cycles += 1
        except BoptestError as exc:
            rep.setdefault("cleanup_errors", []).append(str(exc))
    check("repeated_session_cleanup", ok_cycles == a.sessions, cycles=ok_cycles)

    rep["finished_wall"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    with open(os.path.join(a.out, "%s-report.json" % a.testcase), "w") as fh:
        json.dump(rep, fh, indent=1, sort_keys=True)
    print("FAILED: %s" % rep["failed"] if rep["failed"] else "ALL PASS")
    return 1 if rep["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
