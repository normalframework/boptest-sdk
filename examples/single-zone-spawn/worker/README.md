# Pinned BOPTEST worker compatibility image

This is a derived worker image for the single-zone Spawn examples. It retains the upstream BOPTEST 0.9.0 worker job and REST protocol, copies the pinned upstream worker code and Spawn runtime, and applies a narrow cleanup-order patch for PyFMI/Spawn finalization. It is not an upstream image and must not be pushed under an upstream tag.

The upstream BOPTEST source must be at commit `9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`. The patcher refuses any different BOPTEST version or `job.py` SHA-256 (`64d729001cb00ad0c6c140a99526a8c4e6318a3abc5f9bd6dee0dd1a0602b0a1`). The patch provenance distinguishes the upstream source identity from patcher/helper hashes and records the supplied upstream worker image ID as `operator_supplied`, never as independently verified.

## Fresh build and provision order

Prerequisites: Docker with `linux/amd64` support, the pinned BOPTEST submodule, and a private local bench. Keep `bench.env` private; it is gitignored. From the SDK root, follow this order:

```powershell
# Only for a fresh private bench; this writes ignored bench.env with random local credentials.
if (-not (Test-Path bench.env)) { bash scripts/make-bench-env.sh }
$env:BENCH_PROJECT = 'nf-unified-qualification'
$env:BENCH_WEB_PORT = '18081'
$env:QUAL_UPSTREAM_WORKER_IMAGE = 'nf-boptest/worker:0.9.0-9b1610b'
# Verify project1-boptest is at the expected commit before building.
git -C project1-boptest rev-parse HEAD
# 1. Build the upstream service images from the pinned BOPTEST submodule.
$env:BOPTEST_IMAGE_TAG = '0.9.0-9b1610b'
docker compose -p $env:BENCH_PROJECT --env-file bench.env -f docker-compose.bench.yml build web worker provision

# 2. Build both FMUs and the modern PyFMI runtime from the example sources.
Push-Location examples/single-zone-spawn
python prepare_build.py
python prepare_case.py --variant all
docker build -f Dockerfile.omc -t nf-sdk-single-zone/omc:1.27.1 .
docker run --rm --network none --cpus 2 --memory 4g `
  --mount "type=bind,source=$((Get-Location).Path),target=/audit" `
  nf-sdk-single-zone/omc:1.27.1 /audit/compile.mos
python prepare_case.py --variant all --package
docker build -f Dockerfile.runtime -t nf-sdk-single-zone/runtime:source .
Pop-Location

# 3. Build the derived worker. Supply an image ID only if you want the
#    provenance to record the ID observed by this operator; otherwise it stays unverified.
$env:QUAL_UPSTREAM_WORKER_IMAGE_ID = (docker image inspect $env:QUAL_UPSTREAM_WORKER_IMAGE --format '{{.Id}}')
docker compose -p $env:BENCH_PROJECT --env-file bench.env -f docker-compose.bench.yml -f docker-compose.single-zone-worker.yml build worker

# 4. Start the isolated local upstream BOPTEST bench.
$env:BENCH_WEB_PORT = '18081'
docker compose -p $env:BENCH_PROJECT --env-file bench.env -f docker-compose.bench.yml -f docker-compose.single-zone-worker.yml up -d minio redis mc worker web

# 5. Stage only the two selected FMUs, then provision them through upstream BOPTEST.
python examples/single-zone-spawn/worker/stage_selected_cases.py
$stage = (Resolve-Path out/single-zone-cases).Path
# Wait until GET http://127.0.0.1:18081/version reports upstream version 0.9.0.
docker compose -p $env:BENCH_PROJECT --env-file bench.env -f docker-compose.bench.yml -f docker-compose.single-zone-worker.yml `
  run --rm --no-deps --volume "$($stage):/single-zone-cases:ro" provision `
  python3 -m boptest_submit --shared --path /single-zone-cases
```

After provisioning, query `GET /testcases` from the bench's loopback address and select only `single_zone_spawn_g36` or `single_zone_spawn_thermostat`. Both names derive from the staged directory two levels above `models/wrapped.fmu`, which matches the upstream provisioner convention. The staging helper rejects a missing or unexpected third source FMU, refuses to overwrite a mismatched existing stage, and prints only testcase IDs and SHA-256 hashes. Its output lives in the SDK-root ignored `out/single-zone-cases/` directory.

If rebuilding changes FMU hashes, preserve/move the old ignored staging directory before staging again. The helper
does not delete or silently replace the previous artifacts. For the browser controls, continue with the
[bare thermostat UI](../../thermostat/README.md), setting `BOPTEST_UPSTREAM=host.docker.internal:18081` for this bench.

The OMC image has a separate allowlist that admits only the three pinned source archives used by `Dockerfile.omc`. The runtime image recipe does not copy local context files; its Dockerfile-specific ignore file excludes the entire context.

The first build creates the local pinned upstream worker image used as a build stage. The later build creates the derived compatibility image. Override `QUAL_UPSTREAM_WORKER_IMAGE` with a reviewed published digest when one is available. `QUAL_UPSTREAM_WORKER_IMAGE_ID` may be set from `docker image inspect`; if omitted, the embedded status is `unverified`. The worker Dockerfile allowlist includes only its helper/patcher/tests plus the example's three model resources and `licenses/EnergyPlus-LICENSE.txt`; it excludes the staging helper, compiled FMUs, compiler archives, caches, `.env`, and qualification evidence.

## Run in an isolated local bench

From the SDK root, with a private `bench.env` already created, set `BENCH_PROJECT=nf-unified-qualification` and `BENCH_WEB_PORT=18081` as above. Start only the local BOPTEST bench services:

```powershell
docker compose -p $env:BENCH_PROJECT --env-file bench.env -f docker-compose.bench.yml -f docker-compose.single-zone-worker.yml up -d minio redis mc worker web
```

This publishes the REST API on `127.0.0.1:18081`; MinIO and Redis remain private to the Compose network. The commands do not start the optional BACnet profile. Do not reuse an existing project name or port unless that stack is the intended qualification bench.

## Cleanup patch behavior and tests

During stop, the worker sets the FMI log level, terminates and frees the FMU while its job directory is still present, writes the final archive beside that directory, uploads the archive from its absolute local path under the relative `tests/<test-id>.tar.gz` object key, tags the upload, removes the temporary archive, and then removes the job directory. A termination or free error is logged and re-raised, preserving the working directory for diagnosis.

The build runs two fake-FMU tests in `test_cleanup_compat.py` and a complete patched `Job.cleanup()` integration test in `test_job_cleanup_integration.py`. The integration test executes the SHA-guarded upstream method with fake Redis, S3, and FMU objects. It checks that the S3 upload receives an existing archive path distinct from the exact object key, includes the report written during FMU termination, tags successfully, and removes the archive/job directory only after upload.

The private qualification run used staged FMU `single_zone_spawn_g36` (SHA-256 `182cc60f87eec7c53019e2eda8356236b45ac088a0a1d17bfacd998f8a1b3d61`). Upstream BOPTEST 0.9.0 completed 41 sixty-second REST advances: zone temperature rose 8.604 K during a 20-minute heat hold and fell 5.953 K during a 20-minute zero-command hold. Release and stop completed. The private S3 archive contained the executed model FMU with the same SHA-256, EnergyPlus final reports, and an `eplusout.end` reporting successful completion with zero warnings and zero severe errors. This model is an idealized coupled single-zone example; it is not a calibrated site twin, complete VAV RTU, or proof of NF-generated-controller conformance.

A separate thermostat-baseline case was also run with 25°C heating and 31°C cooling setpoint overrides for 10 × 60 seconds, then released. The zone temperature rose 5.356 K from its initial value. The archive's executed FMU SHA-256 matched staged thermostat FMU `54787d0ecee421eda17e04b86077ceeaa9280757de014de05de23ad785996e73`, and EnergyPlus completed with zero warnings/severe errors. These qualification receipts are local operational evidence, not included in Docker build contexts.

Do not print or commit `bench.env`, publish images, expose the REST service beyond loopback, or point the worker at a field system.
