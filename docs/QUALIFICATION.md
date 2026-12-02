# Local qualification

## December 2, 2026: upstream service and single-zone examples

The upstream dependency is pinned to the latest published release verified on this date: v0.9.0,
commit `9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`. CI verifies the exact SHA and reported release.
The SDK uses upstream BOPTEST-Service, not an additional custom session server. Offline tests run with:

```bash
python -m unittest discover -s tests -t . -v
```

The root bridge image was built with a filtered context and inspected without networking: nine BACnet TTL
maps, zero FMUs and zero downloaded archives. The bridge connects to the upstream runtime rather than
carrying another physics engine. Its startup checks the actual server version, selects once without blind
retry, verifies cadence and cleans up allocated sessions when setup fails.

The standard-library `examples/single-zone/run.py` was independently run against a separate local BOPTEST
bench using upstream `bestest_air`: 120 exact 60-second advances, heating setpoint held at 298.15 K and then
released to the initial 288.15 K echo. Held zone temperature rose 7.149 K; peak modeled heating power was
8.115 kW; the released phase cooled 7.769 K. The approximate heating thermal energy from sampled modeled
power was 2.122 kWh. This is benchmark response, not field energy, annual performance or NF integration.
Tests explicitly reject constant-temperature/zero-heating responses even when command echoes match.

The advanced `examples/single-zone-spawn/` source rebuilt with OpenModelica 1.27.1, Buildings 9.1.1,
MSL 4.0.0 and Spawn 0.4.3. Five steps through upstream BOPTEST TestCase verified standard normalized heat/cool
ports, exclusive external/internal ownership, activated zero, physical ideal-coil heating power and release.
An external 0.5 heating request produced 9,375 W of modeled gas input. This is a bounded command-seam test,
not a generated NF controller comparison or a full RTU/VAV model. The retained annual run's impossible
psychrometric intermediate and wet-bulb nonconvergence remain unresolved and block affected engineering claims.

Configured 36-terminal model migration, actual isolated NF/dashboard timing, field calibration and standalone
alfalfa retirement remain incomplete. Do not turn these narrow passes into a retirement or deployment approval.

## Retained December 1, 2026 evidence

The current bench runs BOPTEST 0.9.0, upstream commit 9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9, linux/amd64. Tests used local HTTP only; no BACnet or NF station writes. Unit tests use doubles and do not establish physics or station integration.

Reproduce core tests:

    python -m unittest discover -s tests -v

Reproduce the bounded live check (existing private local bench):

    python tools/qualify.py --url http://127.0.0.1:18080 --testcase bestest_air --start 36000 --warmup 3600 --steps 30 --override fcu_oveFan_u=0 --observe fcu_reaFloSup_y,fcu_reaPFan_y --override-steps 5 --determinism-steps 60 --sessions 2 --out qualification-out

Observed: 30 valid 60-second baseline advances; two 60-step runs with zero differing numeric values; two repeated select/stop cycles. Baseline advance latency p95 16 ms, max 22.2 ms. Every qualification check passed. The zero-override check ran during an already-off window: the near-zero fan values do not independently demonstrate a physical hold/release response. The timeout test uses an isolated local HTTP responder with 100 ms delay and 10 ms client timeout; it proves fault/no retry, not a failure of the live FMU. Initialization errors stop the allocated session and report failed cleanup.

A separate NF controller harness ran the complex office benchmark for 60 one-minute steps: 3 AHUs, 15 terminals, 174 pressure and 174 SAT writes with matching input echoes; after release pressure returned from 50 to 400 Pa and SAT from 12.51 to 12.88 degrees C. Closed-loop p95 281.7 ms, max 368.1 ms; initialization 241.2 s while other local tests were active. This is accelerated, with a stand-in NF client. It does not prove the real scheduler, station writes or dashboard rendering. Echoes establish command application, not physical tracking.

There is no custom site FMU build qualification. The inspected runtime has PyFMI but no pymodelica/compiler executables. Upstream parsing supports JModelica, OCT and Dymola; installing an unrelated compiler does not automatically qualify the Buildings/Spawn export path. Preserve the native model and verify a compatible exporter, model/library stack and actual custom build before migration.

Independent CDL off/on-event conformance, SAT reference, long-lived checkpoints, actual isolated NF/dashboard integration and target edge qualification remain open. No deployment or worker retirement is approved by this evidence.


Compiler setup follow-up: the isolated JModelica compiler is now installed and validated on a newly compiled first-order model and upstream SimpleRC using the current worker runtime. See `tools/compiler/README.md` and receipts. Earlier statements that no compiler is available describe the pre-setup inventory; the custom Buildings/Spawn/site export remains unqualified.
