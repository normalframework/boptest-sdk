"""BACnet/IP device that exposes one BOPTEST test case.

Points come from the test case's ``models/bacnet.ttl`` (BOPTEST v0.9.0 layout: ``advance`` is analog-output 1,
``time`` is analog-value 2, then measurements and ``*_u`` inputs). The HTTP and stepping logic lives in
``boptest_bridge.core`` and is unit tested without BACnet; this file only wires it to bacpypes.

Environment (see README.md):
  BOPTEST_SERVER, TESTCASE, STEP_SIZE (s), APP_INTERVAL (ms), AUTO_ADVANCE (true | false/oncommand), START_TIME,
  WARMUP_PERIOD, SCENARIO, HTTP_CONNECT_TIMEOUT, HTTP_READ_TIMEOUT, SELECT_TIMEOUT, POLL_MS,
  BACNET_ADDRESS, BACNET_OBJECT_ID, BACNET_OBJECT_NAME, STATUS_OBJECT_BASE, STEP_LOG (path of a JSONL step log).
"""

import json
import os
import sys
import time

import rdflib
import requests
from bacpypes.app import BIPSimpleApplication
from bacpypes.core import run
from bacpypes.debugging import ModuleLogger, bacpypes_debugging
from bacpypes.local.device import LocalDeviceObject
from bacpypes.local.object import AnalogOutputCmdObject, AnalogValueCmdObject
from bacpypes.object import AnalogInputObject, AnalogValueObject, register_object_type
from bacpypes.service.device import DeviceCommunicationControlServices
from bacpypes.service.object import ReadWritePropertyMultipleServices
from bacpypes.task import RecurringTask

from boptest_bridge.core import STATUS_CODES, BoptestClient, BridgeConfig, StepController, build_signals, observation_value, start_session as start_boptest_session

_log = ModuleLogger(globals())


@register_object_type(vendor_id=999)
class LocalAnalogValueObject(AnalogValueCmdObject):
    pass


KLASS = {"analog-value": LocalAnalogValueObject, "analog-input": AnalogInputObject, "analog-output": AnalogOutputCmdObject}
UNITS = {"K": "degreesKelvin", "ppm": "partsPerMillion", "W": "watts", "kg/s": "kilogramsPerSecond", "m": "meters",
         "rad": "radians", "Pa": "pascals", "m/s": "metersPerSecond", "s": "seconds", "1": "noUnits"}
QUERY = ("select ?point ?name ?bacnetRef ?unit where {?point ref:hasExternalReference ?bo . "
         "?bo bacnet:object-identifier ?bacnetRef . ?bo bacnet:object-name ?name "
         "OPTIONAL {?point brick:hasUnit ?unit} }")


def log_line(path, record):
    if not path:
        return
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, sort_keys=True) + "\n")


class Bridge:
    def __init__(self, cfg, client, app, ttl_path, init_payload, inputs_meta, meas_meta, status_base, step_log):
        self.cfg = cfg
        self.client = client
        self.objects = {}
        self.inputs = {}
        self.advance_obj = None
        self.step_log = step_log
        self.inputs_meta = inputs_meta
        g = rdflib.Graph()
        g.parse(ttl_path)
        for _point, name, ref, unit in g.query(QUERY):
            name = str(name)
            klass_name, inst = str(ref).split(",", 1)
            klass = KLASS[klass_name]
            initial = observation_value(init_payload.get(name))
            kw = dict(objectName=name, objectIdentifier=(klass.objectType, int(inst)), presentValue=initial if initial is not None else 0.0,
                      statusFlags=[0, int(initial is None), 0, 0])
            if klass is AnalogOutputCmdObject:
                kw["relinquishDefault"] = initial if initial is not None else 0.0
            obj = klass(**kw)
            meta = inputs_meta.get(name) or meas_meta.get(name) or {}
            u = str(unit) if unit else meta.get("Unit")
            if u in UNITS:
                obj.units = UNITS[u]
            if meta.get("Description"):
                obj.description = str(meta["Description"])[:200]
            app.add_object(obj)
            self.objects[name] = obj
            if name == "advance":
                self.advance_obj = obj
            elif name in inputs_meta:
                self.inputs[name] = obj
        # Bridge status objects, outside the test case's instance range.
        self.status = {}
        for i, (name, desc) in enumerate([
            ("bridge_status", "0 running, 1 fault (stopped advancing), 2 stopped"),
            ("bridge_step_seq", "sequence number of the last completed advance"),
            ("bridge_ok_steps", "advances that returned the expected simulation-time delta"),
            ("bridge_advance_ms", "wall-clock duration of the last advance, ms"),
        ]):
            o = AnalogValueObject(objectName=name, objectIdentifier=("analogValue", status_base + i), presentValue=0.0,
                                  statusFlags=[0, 0, 0, 0], description=desc)
            app.add_object(o)
            self.status[name] = o
        self.ctrl = StepController(client, cfg.step_seconds, cfg.auto_advance, float(init_payload["time"]),
                                   interval_s=cfg.app_interval_ms / 1000.0)

    def signals(self):
        overrides = {}
        for name, obj in self.inputs.items():
            value, priority = obj._highest_priority_value()
            overrides[name] = float(value) if priority else None
        return build_signals(overrides, self.inputs_meta)

    def poll(self):
        if self.advance_obj is not None and not self.cfg.auto_advance:
            value, priority = self.advance_obj._highest_priority_value()
            self.ctrl.observe_advance_counter(float(value) if priority else None)
        outcome = self.ctrl.tick(self.signals)
        if outcome is not None:
            if outcome.ok:
                for k, obj in self.objects.items():
                    if k in self.inputs or k == "advance":
                        continue
                    value = observation_value(outcome.payload.get(k))
                    if value is None:
                        obj.statusFlags = [0, 1, 0, 0]
                    else:
                        obj.presentValue = value
                        obj.statusFlags = [0, 0, 0, 0]
            else:
                for k, obj in self.objects.items():
                    if k not in self.inputs and k != "advance":
                        obj.statusFlags = [0, 1, 0, 0]  # fault: value is the last good one, not current
            self.status["bridge_step_seq"].presentValue = float(outcome.seq)
            self.status["bridge_advance_ms"].presentValue = round(outcome.latency_s * 1000.0, 1)
            log_line(self.step_log, {"seq": outcome.seq, "ok": outcome.ok, "sim_time": outcome.sim_time,
                                     "latency_ms": round(outcome.latency_s * 1000.0, 1), "error": outcome.error,
                                     "wall_time": time.time()})
        self.status["bridge_status"].presentValue = float(STATUS_CODES[self.ctrl.state])
        self.status["bridge_ok_steps"].presentValue = float(self.ctrl.ok_steps)
        if self.ctrl.state == StepController.STATE_FAULT and outcome is not None and not outcome.ok:
            print("bridge fault: %s" % self.ctrl.last_error, file=sys.stderr, flush=True)


class Poller(RecurringTask):
    def __init__(self, bridge, interval_ms):
        RecurringTask.__init__(self, interval_ms)
        self.bridge = bridge
        self.install_task()

    def process_task(self):
        self.bridge.poll()


@bacpypes_debugging
class Application(BIPSimpleApplication, ReadWritePropertyMultipleServices, DeviceCommunicationControlServices):
    pass


def start_session(cfg, client):
    return start_boptest_session(client, cfg.testcase, cfg.start_time, cfg.warmup_period,
                                 cfg.step_seconds, cfg.scenario, cfg.select_timeout_s)


def main():
    cfg = BridgeConfig.from_env(os.environ)
    session = requests.Session()
    client = BoptestClient(cfg.base_url, session, (cfg.connect_timeout_s, cfg.read_timeout_s))
    bridge = None
    name = cfg.testcase
    testid = None
    try:
        init = start_session(cfg, client)
        testid = client.testid
        inputs_meta = client.inputs()
        meas_meta = client.measurements()
        name = client.name()
        device = LocalDeviceObject(
            objectName=os.getenv("BACNET_OBJECT_NAME", cfg.testcase),
            objectIdentifier=int(os.getenv("BACNET_OBJECT_ID", "599")),
            vendorIdentifier=int(os.getenv("BACNET_VENDOR_ID", "999")),
            maxApduLengthAccepted=1024,
            segmentationSupported="segmentedBoth",
            vendorName=os.getenv("BACNET_VENDOR_NAME", "NF BOPTEST bridge"),
        )
        app = Application(device, os.getenv("BACNET_ADDRESS", "0.0.0.0:47808"))
        ttl = os.path.join(os.getenv("TESTCASES_DIR", "./testcases"), name, "models", "bacnet.ttl")
        bridge = Bridge(cfg, client, app, ttl, init if isinstance(init, dict) else {}, inputs_meta, meas_meta,
                        int(os.getenv("STATUS_OBJECT_BASE", "4190001")), os.getenv("STEP_LOG", ""))
        print(json.dumps({"event": "session", "testid": testid, "testcase": name, "step_s": cfg.step_seconds,
                          "auto_advance": cfg.auto_advance, "start_time": cfg.start_time}), flush=True)
        Poller(bridge, cfg.poll_ms)
        run()  # bacpypes stops on SIGINT/SIGTERM
    finally:
        failure = sys.exc_info()[1]
        if bridge is not None:
            bridge.ctrl.stop()
            ok_steps = bridge.ctrl.ok_steps
            failed_steps = bridge.ctrl.failed_steps
            last_error = bridge.ctrl.last_error
        else:
            ok_steps = failed_steps = 0
            last_error = None
            try:
                client.stop()
            except Exception as cleanup:
                last_error = "stop failed: %s" % cleanup
                if failure is None:
                    raise
                print("session cleanup failed: %s" % cleanup, file=sys.stderr, flush=True)
        print(json.dumps({"event": "stopped", "testid": testid, "ok_steps": ok_steps,
                          "failed_steps": failed_steps, "last_error": last_error}), flush=True)


if __name__ == "__main__":
    main()
