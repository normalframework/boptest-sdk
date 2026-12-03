# Optional single-zone thermostat UI

For a new checkout, first follow the [model build and two-case provisioning steps](../single-zone-spawn/worker/README.md).
That walkthrough uses port 18081; set `BOPTEST_UPSTREAM=host.docker.internal:18081` for that separate bench.

This is a small browser client for an already-provisioned upstream BOPTEST single-zone Spawn testcase. It shows the model room temperature and heating/cooling state, with one heat setpoint and Start, Step 1 minute, and Stop. All readings come from the BOPTEST model; the browser contains no plant simulation. The default fixed binding profile in `config.js` targets `single_zone_spawn_g36`; optional `config-thermostat.js` targets `single_zone_spawn_thermostat`. Both map `TZon_y` (K), `oveHea_u` / `oveCoo_u` (K, with a 6 K cooling deadband), applied normalized requests `yHeaApplied_y` / `yCooApplied_y` (unit 1, active above 0.001), and internal requests `yHea_y` / `yCoo_y` (unit 1). Start checks configured input and measurement units against testcase metadata before issuing thermostat commands. Choose the profile at startup with `BOPTEST_CONFIG_FILE`; the page has no testcase selector and does not fall back to another testcase.

The compact header toggles display units and color theme. Temperature inputs and observations display in °F by default, matching the OpenFDD imperial preference; choose °C for SI display. The selected units and theme are stored in browser local storage when available. Temperature calculations and commands remain in kelvin internally and on the API. The collapsed “Model wiring” disclosure shows configured controller identity and the latest returned observation snapshot. It is a compact source-wiring view, not a controller trace; normalized external command ownership is not shown, and this UI does not claim G36 conformance.

“View Modelica algorithms” opens a separate static source viewer so the thermostat session can remain open. Its tabs show a source-derived assembly redraw, the pinned upstream Buildings 9.1.1 G36 CDL diagram and source, and the example's actual plain hysteresis equations. The assembly redraw is not a native Modelica export; the CDL diagram is the native upstream library diagram. The viewer is not attached to a live session and does not infer a remote FMU identity. The Buildings license and source/diagram provenance are included with the assets.

Open the native diagram at full size to inspect its blocks and connections. For an editable wire sheet, use
[OMEdit's Model Widget](https://openmodelica.org/doc/OpenModelicaUsersGuide/latest/omedit.html#model-widget)
with the pinned Buildings library and model sources. Its diagram/text views and zoom tools belong to the
Modelica authoring workflow. The browser viewer does not move individual blocks, lock an edited model layout,
or rewrite equations. Live boundary observations remain on the simulator; unexposed internal CDL states are
not animated. Any real model edit needs rebuilding and qualification before replacing a BOPTEST testcase.

The testcase is a one-zone coupled Spawn/EnergyPlus example with idealized HVAC. It is not a calibrated building, RTU/heat-pump performance model, field twin, or NF generated-controller qualification. This optional UI talks directly to the upstream BOPTEST API through a fixed same-origin reverse proxy; it does not send NF or site commands and does not add a session API or queue.

The API path targets upstream BOPTEST 0.9.0. The testcase must already be installed in that upstream service using the SDK's source/build workflow. This directory does not build or provision the testcase.

## Offline browser fault tests

The tests run against a local fake API, use an OS-assigned loopback port, and never call a BOPTEST service. Install the pinned test-only Playwright dependency and browser, then run:

```powershell
py -m pip install -r requirements-test.txt
py -m playwright install chromium
py -m unittest -v test_ui_faults.py
```

This suite was run locally with Playwright 1.58.0 and Chromium 145.0.7632.6. It covers metadata-unit mismatches, invalid/out-of-bounds targets, missing or non-finite model samples, ambiguous advance failure, exact 60-second clock checks, queued Start cancellation, release/stop behavior, Fahrenheit-to-kelvin commands, unit/theme persistence, and the collapsed model snapshot. Preview screenshots use fake API values only and are not model evidence; generated screenshots and receipts are ignored by Git.

When the testcase is provisioned in an upstream service, `py prove_ui.py` runs a separate live UI/API smoke through the local Caddy proxy. It allocates one new session, advances 40 one-minute intervals, verifies the UI against the returned sample, releases and stops the session, and writes a redacted receipt/screenshots under `evidence/`. It is a manual local qualification utility, not a CI test; it requires an available BOPTEST worker.

```powershell
$env:BOPTEST_UPSTREAM = 'host.docker.internal:18080'
# Optional: select the separately provisioned plain-controller testcase.
# $env:BOPTEST_CONFIG_FILE = 'config-thermostat.js'
docker compose up -d --wait
# Open http://127.0.0.1:18221
docker compose down
```

The browser uses upstream `POST /testcases/{configured testcase}/select-async` to obtain its test ID, polls `GET /status/{testid}` while the upstream status is `Queued`, then initializes. The fixed Caddy proxy permits only the two configured single-zone testcase selection paths. The client does not discover or reuse another session. Each step requests and verifies 60 simulated seconds. Stop attempts to release both thermostat overrides with one final verified step, then sends upstream `PUT /stop/{testid}` even if release could not be verified. A timeout, malformed response, or unexpected time delta after advance is treated as uncertain and is never retried; Stop still attempts to end the owned session. If asynchronous selection times out before BOPTEST returns a test ID, allocation is unknown and Start is locked against blind retry; upstream expiry or administration is the fallback.

Press Stop to release and end the session. Page teardown is not relied on for cleanup; BOPTEST stops sessions when explicitly requested or when its configured worker timeout expires. Pressing Stop during Start requests cancellation and cleans up the known session after selection or initialization returns. If the browser loses the select response before receiving an ID, it reports unknown allocation. No credentials are embedded in the static client. The current local test environment allows the example's anonymous request; authenticated deployments need an appropriately protected same-origin deployment path. Caddy proxies only the fixed testcase selection path, metadata, and session lifecycle paths used by this client.

## Current simplified controls

Run repeats validated one-minute model steps with a one-second wall-time gap until Stop or a fault. The 60 dots repeat each simulation hour; teal is the latest confirmed minute and amber is a pending request. This is accelerated simulation, not wall-time 1x pacing. Stop cancels scheduling and waits for an in-flight step before release/cleanup. The thermostat wiring disclosure and assembly drawing are removed. Algorithm tabs retain Modelica code, static native CDL diagram/source and plain thermostat code, with provenance under collapsed About. Earlier disclosure/assembly descriptions above are historical.
