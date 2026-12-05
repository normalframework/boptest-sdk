# Single-zone Spawn case

For a first run with Claude Code, use the [standalone trial prompt](CLAUDE_TRIAL.md) to build the model, open the thermostat, and collect a test report.

This is a source package for two coupled one-zone BOPTEST case variants. It is an SDK model/build example, not a second server or a replacement for the SDK session API.

The physical model uses the official EnergyPlus 9.6 one-zone envelope, Chicago TMY3 weather, Buildings 9.1.1 `ThermalZones.EnergyPlus_9_6_0`, Spawn 0.4.3, MSL 4.0.0 and OpenModelica 1.27.1. The BOPTEST worker image is upstream v0.9.0 at commit `9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`. Exact archive digests, base-image references and source hashes are recorded in `provenance.json` and `source-manifest.json`.

## Controller variants

- `case/` is the default `WrappedSingleZone` FMU. `useCDL=true` selects the ASHRAE G36 `ThermalZones.ControlLoops` outputs.
- `case-thermostat/` is a separate `WrappedSingleZoneThermostat` FMU with `final useCDL=false`. It selects a simple thermostat with a 1 K total hysteresis band: heat turns on below `THeaSet - 0.5 K` and turns off above `THeaSet + 0.5 K`; cooling turns on above `TCooSet + 0.5 K` and turns off below `TCooSet - 0.5 K`. Inside a band, the previous state is held. No latched call means zero requests; conflicting heat/cool latches fail off.

Both variants use the same zone, envelope, weather, setpoint overrides, capacities (15 kW heat / 20 kW cooling), gas efficiency, cooling COP, fan load, energy integrations, and external command ownership seam. Only the selected internal controller differs. The thermostat baseline is not ASHRAE G36 conformant and makes no conformance claim. Buildings remains a dependency, and the G36 block remains instantiated and computes in baseline mode; its outputs are not selected to own the actuators.

Each external activation claims the combined supervisory layer. The activated channel receives its external request, and the other channel is forced to zero instead of falling back to the internal controller. An activated zero is a hold. Clearing both activations restores the selected internal requests. The ideal coils do not arbitrate simultaneous nonzero external heating and cooling requests; callers should send mutually exclusive commands. Setpoint overrides `oveHea_u` / `oveCoo_u` remain separate controls in kelvin.

This is not a complete single-zone VAV RTU, calibrated site twin, or NF generated-JavaScript qualification. The coils, fan, latent loads, ventilation, and equipment performance curves are intentionally idealized or absent.

## Rebuild and verify

First build the pinned upstream BOPTEST worker image from the SDK root; `Dockerfile.runtime` uses it as a local
build stage. The complete ordered service/build/provisioning steps are in [worker/README.md](worker/README.md).

Run from this directory. Docker must support `linux/amd64`. `prepare_build.py` downloads a missing pinned source archive only after checking its SHA-256. The build runs are offline and bounded to two CPUs and 4 GiB for OMC.

```bash
python3 prepare_build.py
python3 prepare_case.py --variant all
docker build -f Dockerfile.omc -t nf-sdk-single-zone/omc:1.27.1 .
docker run --rm --network none --cpus 2 --memory 4g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-sdk-single-zone/omc:1.27.1 /audit/compile.mos
docker run --rm --network none --cpus 2 --memory 4g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-sdk-single-zone/omc:1.27.1 /audit/check_thermostat.mos
python3 prepare_case.py --variant all --package
docker build -f Dockerfile.runtime -t nf-sdk-single-zone/runtime:source .
docker run --rm --network none --cpus 2 --memory 3g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-sdk-single-zone/runtime:source /audit/verify_controller_options.py
python3 write_manifest.py
```

`compile.mos` builds the FMUs sequentially: `WrappedSingleZone` to `case/wrapped.fmu`, then `WrappedSingleZoneThermostat` to `case-thermostat/wrapped.fmu`. It clears old FMU outputs first, exits nonzero on source-load or build failure, and checks that each new FMU exists and is nonempty. `prepare_case.py` supports `--variant g36`, `--variant thermostat`, or `--variant all` (default). Run it before compilation to create the case configuration and weather data. After compilation, pass `--package` to explicitly package resources into the selected FMU(s); without that flag, it never modifies an FMU. Case JSON configuration files are source inputs and remain visible to Git; generated resources, archives, FMUs, compile outputs and Python caches are ignored.

`check_thermostat.mos` builds and runs the actual Modelica block on fixed inputs in OMC. It rejects simulator assertion logs and checks heat/cooling on edges, in-band holds, off edges, neutral state, no simultaneous calls, and completed simulation time. It does not use a Python controller replica.

`verify_controller_options.py` runs both local FMUs through the pinned upstream BOPTEST 0.9.0 `TestCase`. It checks initialization, exact 60-second advances, heat-only/cool-only ownership, activated zero, physical response, and release to each selected internal reference. Its separate release probe holds applied heat at zero while bounded maximum setpoints drive positive internal heat, then verifies release changes applied heat to that internal request. The script deactivates those setpoint overrides afterward. It also exercises thermostat transitions through the compiled physical FMU and compares common external-command steps between variants. `verify_command_override.py` remains the existing default-G36-only seam check. These checks do not establish NF generated-JavaScript conformance or field qualification.

The container recipes use `/audit` as their mount point and do not depend on a workstation-specific path. The package does not bundle a server UI or prebuilt FMU.

The separate [bare thermostat UI](../thermostat/README.md) uses these cases through the upstream REST service.

## Known qualification limit

The previously executed coupled annual run emitted EnergyPlus 9.6 psychrometric warnings: saturation-pressure temperature out of range, including an intermediate input of -596.97°C, and wet-bulb iteration nonconvergence. Finite hourly zone temperatures did not establish that those warnings were harmless. The warnings were not suppressed or corrected by changing physical outputs. Engineering/field acceptance remains pending warning investigation. Annual totals from this coupled ideal-HVAC model and the separate native RTU reference are not an equivalence or savings comparison.

The historical seed FMU hash is retained in `provenance.json` for lineage only. That FMU was built before the external-command seam and is not distributed here. Rebuilding updated sources does not clear the psychrometric warning status or qualify generated NF controller behavior.

## Provenance and licenses

The envelope originated from the EnergyPlus 9.6 one-zone example and was prepared for the coupled Spawn case. Weather inputs are the included Chicago TMY3 files. The Modelica libraries and BOPTEST worker are pinned in the build recipes. License notices for the included EnergyPlus and Modelica-related material and the retained BOPTEST notice are in `licenses/`. No native annual-reference IDF, UI, site records or lab server are copied into this package.
