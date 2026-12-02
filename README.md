# boptest-sdk

Normal Framework integration around [BOPTEST](https://github.com/ibpsa/project1-boptest): a pinned BOPTEST service
(submodule `project1-boptest`), a BACnet/IP bridge that exposes one test case as a BACnet device, and the tooling to
build, run and qualify that stack locally. BOPTEST is the model runtime; this repository does not contain a physics
engine.

## Start with one zone

After starting and provisioning the local bench below, run:

```bash
python examples/single-zone/run.py --url http://127.0.0.1:18080
```

This standard-library client runs the upstream `bestest_air` single-zone model for 120 simulated minutes,
checks a heating override and its physical response, releases it, and stops the session. It needs no compiler
and does not start another server. See [the example](examples/single-zone/README.md).

For the combined Modelica/Spawn/EnergyPlus route, see the source-build
[single-zone Spawn example](examples/single-zone-spawn/README.md). Its command seam was built and tested;
its annual psychrometric warnings remain under review. The basic `bestest_air` example is a separate upstream
benchmark, not proof that the advanced case or a configured site twin is qualified.

The selected architecture uses upstream BOPTEST-Service directly, with thin NF bindings and tests. It does not
require a custom replacement session server. [Responsibilities and limits](docs/BOPTEST_NF_ARCHITECTURE.md).

## Pins

| Component | Pin |
|---|---|
| BOPTEST | v0.9.0, `9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9` (submodule) |
| BOPTEST worker | upstream `service/worker/Dockerfile` at that pin (Ubuntu 20.04, Spawn light-0.4.3-7048a72798, PyFMI 2.14, Python 3.11) |
| Bridge | `python:3.11-slim-bookworm`, bacpypes 0.18.7 (bacpypes needs `asyncore`, removed in Python 3.12) |
| Object store | `ghcr.io/natlabrockies/alfalfa/minio:RELEASE.2024-04-18T19-09-19Z`, `.../mc:RELEASE.2022-12-13T00-23-28Z` |
| Redis | `redis:7.4.2-alpine` |

`compatibility-manifest.json` records the exact SHAs, lock-file hashes, locally available image IDs/platforms, FMU
hashes and host. Upstream platform constraints, observed local images, and qualification status are separate fields;
an available image is not evidence that the platform was tested. Regenerate it with `make manifest` after `make build`.
Public `minio/minio` and `quay.io/minio` images could not be
pulled on 2026-12-01 (repository removed or authentication required); the mirror above is what the upstream BOPTEST
Compose file's MinIO is replaced with. Set `MINIO_IMAGE` / `MC_IMAGE` to use another pinned build.

Supported platform: linux/amd64. linux/arm64 is not supported: the upstream worker image and the test-case FMUs ship
x86_64 binaries only. `Dockerfile.worker.multiarch` was removed for that reason.

## Local bench (no registry, no push)

```bash
git submodule update --init project1-boptest
make bench-env        # bench.env with random local-only credentials; never commit it
make build            # builds web, worker, provision and bacnet images locally
make bench-up         # web on 127.0.0.1:18080 (BENCH_WEB_PORT); object store and redis are not published
make bench-provision  # uploads the test cases to the private bucket
make qualify          # or: python tools/qualify.py --url http://127.0.0.1:18080 --testcase bestest_air ...
make manifest
make bench-down       # add `docker compose ... down -v` to drop stored results
```

`docker-compose.bench.yml` differs from the older `docker-compose.yml` / `docker-compose.local.yml` on purpose: the API
is bound to localhost, the bucket is private, there is no job-queue flush on start, and the BACnet bridge joins only
the bench network. Publishing is `make push REPO=... VERSION=...` and nothing else in the Makefile pushes.

One worker runs one test at a time. A session that is never stopped holds the worker until `BOPTEST_TIMEOUT` (900 s),
and selects queue behind it; stop sessions explicitly (`PUT /stop/{testid}`). After a worker restart, queued jobs from
before the restart still run; stop their test ids or flush the queue deliberately.

## Bridge behaviour

`app.py` wires `boptest_bridge/core.py` to bacpypes. The core is unit tested without BACnet or network
(`make test`). Guarantees:

- The values published after an advance are the ones that advance returned. The previous bridge published the
  buffered response of the advance before it (one interval of lag).
- `AUTO_ADVANCE=false` (or `oncommand`) advances only when the `advance` analog output (BOPTEST v0.9.0 `bacnet.ttl`,
  object 1) is written with a larger value; writing 0 resets the counter. The previous bridge read the setting and
  ignored it.
- Every HTTP call has a (connect, read) timeout. The advance runs on a worker thread, so a slow or stalled model does
  not block BACnet service. A failed, timed-out or non-JSON advance is not retried: the bridge stops advancing and sets
  `bridge_status` = 1 and the BACnet fault flag on measurements, because the server may or may not have applied that
  step. A simulation-time delta other than `STEP_SIZE` is also a fault.
- A zero-valued override is sent with `_activate = 1`; a relinquished input is sent with `_activate = 0`. An input
  whose `_activate` the model does not declare is rejected.
- `START_TIME` defaults to 0 (start of the model year). `START_TIME=now` (wall-clock epoch seconds) is refused.
- Defaults: `STEP_SIZE=60`, `APP_INTERVAL=60000` (1x). Status objects `bridge_status`, `bridge_step_seq`,
  `bridge_ok_steps`, `bridge_advance_ms` are analog values from instance `STATUS_OBJECT_BASE` (4190001).

The upstream BOPTEST v0.9.0 proxy (`project1-boptest/bacnet/BopTestProxy.py`) was evaluated as the alternative. It
adds the `advance` and `time` points this bridge uses, but it publishes the previous response, has no HTTP timeouts,
runs the advance on the BACnet thread and has an `elif name in 'advance'` substring test. This bridge keeps its
point layout and fixes those; the fixes are candidates to send upstream.

## Normal Framework integration architecture

The selected integration uses upstream BOPTEST REST as the simulation session owner. BOPTEST selects a testcase,
queues and tracks the worker, initializes and advances the model, reports inputs and measurements, stores results,
and stops the test session. The Normal Framework integration belongs in the NF repository as a thin graph-binding
and safety adapter over those existing endpoints. It should validate stable graph identities and port bindings,
check the actual BOPTEST version and input metadata, enforce units and effective command bounds, retain sequence and
observation quality, and fail closed without retrying an ambiguous advance. It must not create a second session API,
worker queue, or simulation lifecycle service.

`project_model.graph` contains the SDK's validated graph identity and binding helper. The former `unified_sim`
session service, its compose/Docker recipe and its native EnergyPlus worker experiment are retired prototypes, not
part of the selected runtime architecture. Their source is preserved outside this repository in the local migration
work directory; see [the integration architecture](docs/BOPTEST_NF_ARCHITECTURE.md). The Python BACnet
bridge remains a separate optional client for exposing a BOPTEST testcase as a BACnet device; it is not an NF
session coordinator.

The bridge image copies only its runtime modules and BOPTEST `bacnet.ttl` point maps; FMUs and compiler artifacts
belong to the upstream worker/provision build contexts and are not included in the bridge image.

## Qualification evidence

See `docs/QUALIFICATION.md` for what was run, on which host, with measured latencies, and what was not run.


## Custom-model and quality follow-up (2026-12-01)

Run `python -m unittest discover -s tests -v` for the bridge and preflight regressions. `tools/site_model_preflight.py --layout LAYOUT.json --design DESIGN.json --native-bundle BUNDLE.json --out inventory.json` inventories and hashes a configured native preset. It explicitly does not build a BOPTEST model, establish calibration or qualify an installed compiler. The current local bench has no supported custom-model compiler; existing FMUs and PyFMI only establish runtime capability.

Missing/non-finite bridge observations are faulted; the last numeric BACnet value is not fresh telemetry. Finite zero is valid. Completed packets must be consumed before another advance can be dispatched. Qualification injects a bounded local HTTP delay for timeout/no-retry testing, so a fast live model cannot turn that test into a false failure. Live HTTP qualification is distinct from actual NF/BACnet/dashboard acceptance, which is still required before deployment.


Compiler setup follow-up: the isolated JModelica compiler is now installed and validated on a newly compiled first-order model and upstream SimpleRC using the current worker runtime. See `tools/compiler/README.md` and receipts. Earlier statements that no compiler is available describe the pre-setup inventory; the custom Buildings/Spawn/site export remains unqualified.
