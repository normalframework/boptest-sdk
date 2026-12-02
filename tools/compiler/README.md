# BOPTEST compiler setup: installed and smoke-tested

The basic setup problem is now solved locally. A pinned JModelica compiler container built new FMI 2.0 co-simulation FMUs, and the existing BOPTEST worker runtime successfully executed them. No commercial compiler license was needed for these examples.

This follows BOPTEST 0.9.0's own [testing Dockerfile](https://github.com/ibpsa/project1-boptest/blob/v0.9.0/testing/Dockerfile) and [parser workflow](https://github.com/ibpsa/project1-boptest/blob/v0.9.0/parsing/README.md). The base image was available and was actually downloaded. Earlier investigation established that a compiler was absent, not that one could not be installed; this execution closes that narrower gap.

## Installed stack

- Local image: `nf-boptest/compiler:jmodelica-9b1610b`.
- Compiler base: `lbnlblum/ubuntu-1804_jmodelica_trunk@sha256:b7195e58a521636f2f56e1999fe6f0cdca64127fd3c2f575c6a0f6432b4778a9`.
- Local compiler image ID: `sha256:c871208c1150cef1e81d76864a0632575a2c25ec981ce803af9460440d6e091c`.
- BOPTEST parser/data sources: upstream commit `9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`.
- IBPSA library: commit `a8b77f6d2820c52a63cd5964db6db9913a5f669d`, matching upstream's test-container recipe; downloaded source is SHA-256 verified.
- Runtime image: `nf-boptest/worker:0.9.0-9b1610b`, ID `sha256:b8eeba7986217660efa7f7575b16b24831942533bdd1269e5e6b541d28a09a8a`.

The compiler is a legacy Ubuntu 18.04 / Python 2.7 toolchain kept inside a build container. It is not installed into Windows Python or the application's Python environment. Modern PyFMI in the separate worker image performs the runtime checks. Compilation/runtime test containers had no network, no published ports and bounded CPU/memory, and were removed on exit. Existing services were not restarted or changed.

## What passed

1. A new first-order model compiled to FMI 2.0 co-simulation in approximately 2.2 seconds. The current worker runtime executed 60 steps of 60 seconds, with maximum absolute error `2.36e-6` against the independent analytical solution.
2. The unchanged upstream `parsing/SimpleRC.mo` compiled through the actual BOPTEST parser to `wrapped.fmu`, `wrapped.mo` and `kpis.json` in approximately 7.0 seconds.
3. That newly compiled RC model ran in the current worker runtime: two 60-step cases at 60 seconds/step, with heater overrides of 0 W and 3,000 W, then ten release steps each. The observed temperature difference after one hour was 9.069683 K versus the analytical 9.069710 K, an error of approximately 0.000027 K. Heater power matched the modeled efficiency, and deactivation restored the model's controller.

These are newly compiled artifacts, not copies of the prebuilt benchmark FMUs. The receipts include FMU hashes. The RC example warns about absent Resources/days/config files because it is a parser example, not a complete provisioned BOPTEST HTTP test case. Those warnings are retained; no claim of full HTTP-case provisioning is made.

## Where the reusable files live

The SDK candidate contains `tools/compiler/` with the pinned Dockerfile, source downloader, upstream parser/data snapshot, smoke scripts, provenance and this runbook. The companion ZIP preserves those files outside `%TEMP%`, excluding generated FMUs, compiler binaries, Python caches and downloaded library archives. `prepare_sources.py` retrieves and checks the pinned IBPSA source when rebuilding.

To rebuild from that directory under WSL Ubuntu, using its `/mnt/c/...` path:

```bash
python3 prepare_sources.py
docker build --platform linux/amd64 -t nf-boptest/compiler:jmodelica-9b1610b .
docker run --rm --network none --cpus 2 --memory 3g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-boptest/compiler:jmodelica-9b1610b /audit/compile_smoke.py
docker run --rm --network none --cpus 2 --memory 3g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-boptest/compiler:jmodelica-9b1610b /audit/compile_simple_rc.py
docker run --rm --network none --cpus 1 --memory 2g \
  --mount type=bind,source="$PWD",target=/audit \
  --entrypoint /miniconda/envs/pyfmi3/bin/python \
  nf-boptest/worker:0.9.0-9b1610b /audit/run_smoke.py
docker run --rm --network none --cpus 1 --memory 2g \
  --mount type=bind,source="$PWD",target=/audit \
  --entrypoint /miniconda/envs/pyfmi3/bin/python \
  nf-boptest/worker:0.9.0-9b1610b /audit/run_simple_rc.py
```

The worker image above is already installed locally. The compiler build downloads its explicitly pinned Python dependencies; actual compiler execution and runtime tests do not require networking. Use the recorded immutable image IDs for exact local replay. Rebuilt FMUs may have different byte hashes due to generated timestamps; compare source provenance and numerical acceptance too.

## What remains

The ACME-specific build gate remains open for a different reason now: we have not built or validated its Modelica/Buildings/Spawn model and full HVAC topology with this compiler. The complex-office example uses Dymola and Buildings 9.1.1; passing a small IBPSA RC example does not establish compatibility with that model or the custom RTU/VAV system.

The next bounded test is the required Buildings/Spawn export path, followed by a small RTU/VAV prototype with measured physical responses. If that compiler/model combination fails, record the actual error and assess a supported exporter rather than rewriting physics to make compilation pass. The existing native worker stays available. No ACME model, NF station, dashboard, production deployment or worker retirement was changed by this setup work.
