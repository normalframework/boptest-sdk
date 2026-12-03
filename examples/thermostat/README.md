# Optional single-zone thermostat

This dependency-light browser client connects directly to an already-provisioned upstream BOPTEST 0.9.0 testcase. It does not provide a second simulator, session service, or NF/site command path. For a new checkout, follow the [model build and two-case provisioning guide](../single-zone-spawn/worker/README.md). That guide uses port 18081; the SDK bench default is port 18080.

The fixed default profile in `config.js` selects `single_zone_spawn_g36`; `config-thermostat.js` selects `single_zone_spawn_thermostat`. Select the profile before starting Compose with `BOPTEST_CONFIG_FILE`. The page has no testcase selector and does not fall back to another testcase. Both cases are one-zone coupled Spawn/EnergyPlus examples with idealized HVAC. They are not calibrated buildings, RTU/heat-pump performance models, field twins, or NF generated-controller qualifications.

## Thermostat controls

Start allocates a new upstream session, checks the configured ports and units against testcase metadata, initializes it and sets a 60-second step. Step 1 minute sends one bounded setpoint command and verifies the returned model time and command echoes. Run repeats those one-minute steps serially with a one-second wall-time gap until Stop or a fault. The 60 dots wrap each simulated hour: teal marks the most recently confirmed minute; amber marks a pending request. They show progress, not a finite run horizon or controller trace.

The heat setpoint also sets the cooling reference 6 K higher. The temperature display defaults to °F (matching the OpenFDD imperial preference); the unit toggle can select °C. The theme and unit choices persist in browser local storage when available. Commands and calculations stay in kelvin and are validated against upstream metadata bounds; a display-unit change does not advance the model.

Stop cancels Run scheduling immediately. If an advance is in flight, cleanup waits for its response. When session state is certain and an override is active, Stop attempts one verified release step, then sends upstream `PUT /stop/{testid}`. If an advance outcome is uncertain, it skips another advance and still attempts the session stop. Known stop failures retain the session ID so Stop can be retried. If selection may have allocated a session but no test ID was received, the UI blocks blind retry; upstream expiry or administrative inspection is needed.

## Model source views

“View Modelica algorithms” opens a separate tab, preserving the active thermostat page. The viewer has three tabs:

- **Modelica code:** `SingleZoneLab.mo` and `WrappedSingleZone.mo`.
- **G36 CDL:** the static native Buildings 9.1.1 `ThermalZones.ControlLoops` diagram and its source. Open the image to view it full size.
- **Plain thermostat:** the actual `ThermostatHysteresis.mo` source.

These are source views, not live controller traces. The CDL diagram is a static upstream library image; the viewer does not expose internal timers, latches or PI states, identify the remote FMU, or claim G36 conformance. Provenance hashes and the Buildings license are under the collapsed About section.

## Run locally

The example uses a fixed same-origin Caddy proxy. Its default upstream is `host.docker.internal:18080`; set the environment variable to the host and port of the provisioned BOPTEST service when needed:

```powershell
$env:BOPTEST_UPSTREAM = 'host.docker.internal:18080'
# Optional: choose the plain-controller case before startup.
# $env:BOPTEST_CONFIG_FILE = 'config-thermostat.js'
docker compose up -d --wait
# Open http://127.0.0.1:18221
docker compose down
```

The client uses upstream async selection, polls the known session status, then initializes. Caddy allows only the two fixed testcase selection routes and the metadata/session lifecycle routes used by the client. It does not expose arbitrary upstream API paths. Credentials are not embedded in the static client; authenticated deployments need an appropriately protected same-origin deployment.

## Offline tests and live smoke

The offline browser tests use a local fake API and do not contact BOPTEST. Install the pinned test-only Playwright dependency and Chromium, then run:

```powershell
py -m pip install -r requirements-test.txt
py -m playwright install chromium
py -m unittest -v test_ui_faults.py test_algorithm_assets.py test_algorithm_views.py
```

The browser suite covers startup/cleanup, command bounds, finite model samples, uncertain advances, release/stop, display/theme preferences and source-view behavior. Asset tests verify that packaged source files match the model sources and the recorded upstream diagram hashes. Preview screenshots use fake API data only; they are not model evidence. Local verification used Playwright 1.58.0 and Chromium 145.0.7632.6.

When a provisioned BOPTEST worker is available, `py prove_ui.py` runs a separate live UI/API smoke through the local Caddy proxy. It allocates one new session, checks the displayed temperature against the API after 40 manual one-minute steps, runs three automatic steps, and verifies release and stop. It writes a redacted receipt and screenshots under `evidence/`. This is a manual smoke, not a CI test or full seasonal qualification; it requires an available worker. Do not reuse another client's session.
