# Single-zone upstream BOPTEST example

`run.py` is a short standard-library client for the upstream `bestest_air` testcase already served by BOPTEST. It selects and initializes a testcase, verifies a one-minute step, discovers input and measurement metadata, runs a baseline, holds a bounded cooling-setpoint override, releases it, checks model time and input echoes, and always stops the allocated testcase in a `finally` block.

Run it against an existing BOPTEST server:

```bash
python examples/single-zone/run.py --url http://127.0.0.1:18080
```

The default run advances 120 simulated minutes: 20 minutes baseline, 40 minutes with `con_oveTSetHea_u=298.15 K`, and 60 minutes after release. The setpoint is checked against metadata returned by the selected model before it is sent. The default winter start must be at least 1 K below the setpoint; otherwise the result is `INCONCLUSIVE`. A `PASS` requires more than 100 W measured heating power, at least a 0.5 K temperature rise during the held phase, activation release with the input echo restored, and at least a 0.25 K temperature fall during release. Constant-temperature or zero-heat responses fail these checks. The output reports measured zone temperature and heating/cooling power. Energy is an approximate rectangular integration of the one-minute power samples, not a BOPTEST KPI or site-energy result. The example does not build or serve a model and downloads no binaries or result files.

This demonstrates a basic upstream BOPTEST API control cycle against a standard single-zone benchmark. It does not establish behavior of an NF controller, a custom Spawn model, or any physical site. The controlled phase uses a temperature setpoint, not a direct coil command, and its measured thermal response is reported rather than assumed.
