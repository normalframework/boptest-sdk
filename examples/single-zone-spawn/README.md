# Single-zone Spawn case

This is a source package for the coupled one-zone BOPTEST case. It is a model/build example for the SDK's worker lifecycle; it is not a second server or a replacement for the SDK session API.

The coupled model uses the official EnergyPlus 9.6 version of the one-zone envelope, Chicago TMY3 weather, Buildings 9.1.1 `ThermalZones.EnergyPlus_9_6_0`, Spawn 0.4.3, MSL 4.0.0 and OpenModelica 1.27.1. The BOPTEST base worker is upstream v0.9.0 at commit `9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`. Exact archive digests, base-image references and source hashes are recorded in `provenance.json` and `source-manifest.json`.

## Scope

- One 232.2576 m² zone and a coupled EnergyPlus envelope / Modelica zone air balance.
- The ASHRAE G36 `ThermalZones.ControlLoops` zone subsequence drives default ideal sensible HVAC requests.
- Heating capacity is 15 kW, cooling capacity is 20 kW, gas efficiency is 0.8, cooling COP is 3, and an active request adds a fixed 300 W fan load.
- The bounded normalized actuator requests are `oveHeaCmd_u` and `oveCooCmd_u`, each from 0 to 1, with standard BOPTEST `oveHeaCmd_activate` and `oveCooCmd_activate` flags. Both are `Buildings.Utilities.IO.SignalExchange.Overwrite` blocks at the controller-to-HVAC boundary. Either external flag claims the combined supervisory layer: the activated channel receives its external command, and the other channel is forced to zero rather than falling back to the internal G36 request. With both flags false, both channels return to the internal reference. Thus heat-only and cool-only holds cannot fight the internal controller, and an inactive channel cannot revive a previously held external value. The plant reports internal requests separately from applied requests.
- Setpoint overrides `oveHea_u` / `oveCoo_u` remain separate controls in kelvin. They do not substitute for normalized heat/cool commands.

The combined ownership rule prevents the internal reference and an external controller from simultaneously owning either actuator request. A caller should send mutually exclusive heating and cooling requests; these ideal coils do not arbitrate simultaneous nonzero commands when both external flags are active.

This is not a complete single-zone VAV RTU, equipment performance-curve model, calibrated site twin, or NF generated-JavaScript qualification. The cooling/heating coil, fan, latent loads, ventilation, and equipment curves are intentionally idealized or absent.

## Rebuild

Run the commands from this directory. Docker must support `linux/amd64` images. The BOPTEST worker image tag below is built from the SDK's pinned upstream v0.9.0 checkout; it is an explicit base-image dependency of the runtime recipe.

```bash
python3 prepare_build.py
docker build -f Dockerfile.omc -t nf-sdk-single-zone/omc:1.27.1 .
docker run --rm --network none --cpus 2 --memory 4g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-sdk-single-zone/omc:1.27.1 /audit/compile.mos
python3 prepare_case.py
docker build -f Dockerfile.runtime -t nf-sdk-single-zone/runtime:source .
docker run --rm --network none --cpus 2 --memory 3g \
  --mount type=bind,source="$PWD",target=/audit \
  nf-sdk-single-zone/runtime:source /audit/verify_command_override.py
python3 write_manifest.py
```

For a BOPTEST runtime execution, use the SDK's disposable local bench and the compiled case artifact under `case/`. This package intentionally does not bundle a prebuilt FMU or a server UI. `prepare_case.py` creates the BOPTEST data resource from the included weather input and repackages resources into the newly compiled FMU. Generated archives, FMUs, data files, compile outputs and Python caches are ignored by this example's `.gitignore`.

`verify_command_override.py` runs the upstream BOPTEST 0.9.0 `TestCase` directly against the FMU. It checks input metadata bounds, heat-only/cool-only ownership, held zero, physical gas-power response, and release to the internal reference. This is a short seam test, not NF generated-JavaScript conformance or field qualification.

The container recipe uses `/audit` as its container mount point. It does not depend on the original workstation's Codex output folder.

## Known qualification limit

The previously executed coupled annual run emitted EnergyPlus 9.6 psychrometric warnings: saturation-pressure temperature out of range, including an intermediate input of -596.97°C, and wet-bulb iteration nonconvergence. Finite hourly zone temperatures did not establish that those warnings were harmless. The warnings were not suppressed or corrected by changing physical outputs. Engineering/field acceptance remains pending warning investigation. Annual totals from this coupled ideal-HVAC model and the separate native RTU reference are not an equivalence or savings comparison.

The historical seed FMU hash is retained in `provenance.json` for lineage only. That FMU was built before the external-command seam and is not distributed here. A successful rebuild of the updated sources does not clear the psychrometric warning status or qualify generated NF controller behavior.

## Provenance and licenses

The envelope originated from the EnergyPlus 9.6 one-zone example and was prepared for the coupled Spawn case. Weather inputs are the included Chicago TMY3 files. The Modelica libraries and BOPTEST worker are downloaded from the pinned public sources in the build recipe. License notices for the included EnergyPlus and Modelica-related material and the retained BOPTEST notice are in `licenses/`. No native annual-reference IDF, UI, test results, FMU, site records or lab server are copied into this package.
