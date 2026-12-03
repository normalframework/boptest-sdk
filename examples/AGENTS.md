# Simulator UI specification

Applies to simulator HTML/CSS/JavaScript examples in this directory. Keep model/build scripts on their documented pinned toolchain. Follow the repository-wide `docs/CLIENT_CONTRACT.md` and `docs/IMPLEMENTATION_SCOPE.md`. The visual direction is a compact industrial instrument panel; do not include private site-specific pages or engineering data.

## Visual direction: industrial field lab

- Use a dark navy background, bordered equipment panels, teal active controls, amber cautions, red faults and green LCD readouts. Match these tokens:

  ```css
  --bg:#0a1424; --panel:#101e34; --panel2:#152741; --line:#24395a;
  --text:#e2eaf4; --muted:#93a7c1; --teal:#2bb3a3; --teal2:#1d7f75;
  --amber:#f2a93b; --red:#e5484d; --lcd:#a6d45e; --lcdtxt:#18260c;
  ```

- Use condensed engineering headings (Rajdhani/Arial Narrow fallback), readable sans-serif labels (IBM Plex Sans/Segoe UI) and monospaced values (IBM Plex Mono/Cascadia Mono). Bundle licensed fonts or use system fallbacks; require no font CDN.
- Default to a bare thermostat: room temperature, one temperature setpoint, Start, Step 1 minute and Stop. A small status/model-time line is enough. No warning modal, acknowledgment checkbox, tabs, large evidence panels or decorative complexity. Show actual connection failures inline.
- The optional `thermostat` example may add a collapsed “Model wiring” disclosure beneath the bare controls. Keep it closed initially; show only configured source identity and values from the latest returned model sample. Label it an observation snapshot, keep unavailable values unknown, and do not present it as a controller trace, NF output, or conformance claim. Small persisted theme and temperature display-unit toggles are allowed; they must not add simulation requests or change SI/API command values.
- User amendment, December 3: offer separate read-only algorithm views for the Modelica assembly, native upstream G36 CDL block diagram, and plain thermostat equations. Keep the operating thermostat simple. Attribute and pin native diagrams/source; distinguish source-derived assembly illustrations from native exports. Alternate algorithm views do not select a testcase, simulate a controller in JavaScript, or claim to show live internal states.
- Keep simulator operation and algorithm inspection in separate views/tabs. Preserve an owned simulator session when opening source views. Use native Modelica tooling (OMEdit) for actual block placement, connection or equation editing; the browser source viewer is not a replacement Modelica editor. A future presentation-only wire-sheet layout must explicitly distinguish layout from model edits and keep connections/source identities intact. Do not build a custom editor or internal-state instrumentation just for cosmetic activity highlights.
- UI stack: dependency-light HTML/CSS/JavaScript and SVG, native upstream diagram assets, NF/OpenFDD theme/unit preferences. Backend: pinned upstream BOPTEST service, thin client, documented worker compatibility patch and qualified Modelica/Spawn/EnergyPlus FMUs. No JavaScript physics, duplicate session service or automatic recompilation from visual edits. Keep actual versions and source/license hashes with the assets; upgrade compatible toolchains through rebuild/qualification, not a blanket latest-version substitution.
- Show live input/output values and active paths only for outputs the selected model actually exposes and the adapter validates. Unexposed CDL timer, latch or PI internal states remain unknown; never infer each block's activity from a final heating/cooling demand. Read-only algorithm source views must not appear to be a live debug trace.
- Keep the thermostat in one compact responsive card with visible units and keyboard focus. For a future larger simulator only, use an equipment schematic beside an approximately 380 px instrument dock, stacking below 760 px. Do not add that layout to the minimal example.
- Draw equipment, pipes, ducts, sensors, valves and instrument faces with reusable SVG/HTML components. Connect them through project graph IDs and declared ports. Avoid a fixed layout or names belonging to one building. Animation indicates confirmed model state; decorative movement is not simulation evidence.

## Physics and integration requirements

1. Use upstream BOPTEST for selection, initialization, step configuration, advance, results and stop. A Modelica/Buildings model may couple an EnergyPlus envelope through Spawn. The UI is a thin client, not another physics engine or session coordinator. A fixed same-origin proxy is acceptable when required by browser CORS.
2. Keep the bare single-zone example usable without Normal Framework. NF integration is a separate client of the same model/API. Identify the actual testcase, FMU/build identity, compatible versions and qualification limits.
3. Building/equipment records, topology, point bindings, controller settings and capabilities belong in validated configuration. Site-specific models are custom engineering work; do not present a generic benchmark as a calibrated site twin.
4. Source all engineering values and curves from returned model results or explicitly identified measured/design data. Never reuse JavaScript random numbers, canned traces, relaxation equations or cosmetic interpolation as live plant physics. Label design, assumed, derived, command-echo and model-state values separately.
5. A one-minute step must request and verify 60 simulated seconds. Display simulation time separately from wall time. Permit one advance in flight; do not blindly retry an uncertain advance. Run/pause changes scheduling, while release/stop have distinct control semantics.
6. Discover supported inputs, units and bounds. Show requested commands separately from accepted/applied values and physical feedback. Unsupported controls remain disabled. Preserve null/stale/fault status; never replace missing values with plausible numbers or zero.
7. Display actual returned samples against model time; do not fake a ticking temperature between steps. Keep detailed diagnostics and qualification limits in the README/evidence files. The minimal UI needs only concise connection/error status.
8. Use HTML/CSS/JavaScript with minimal dependencies. Keep credentials out of browser code and Git. Simulation controls never write to real HVAC; field operation requires a separate authorized integration.

## Acceptance evidence

Demonstrate real initialization, minute stepping, a bounded override, physical response, release and stop. Test a disconnected backend, missing observations, rejected commands and an ambiguous timeout. A constant-temperature fake with successful echoes must not pass a physical-response check. Capture the rendered desktop/mobile UI and correlate visible values with the actual API result. Record PASS/FAIL/NOT RUN honestly; attractive graphics alone prove nothing about the model.

## Current UI simplification

Remove the thermostat wiring snapshot and assembly redraw. Keep the plain thermostat, theme/unit switches and manual Step plus continuous Run/Stop. Run serializes validated 60-second advances with a one-second wall-time gap; halt on errors without blind retry. Stop cancels scheduling immediately and waits for any in-flight step before release/cleanup. Sixty dots repeat per simulation hour: highlight confirmed minute samples and distinguish pending requests. They are not a finite horizon or controller trace. Algorithm tabs show Modelica code, the native static CDL diagram/source and plain thermostat source once. Put provenance/hashes/license links in collapsed About, not ordinary product flows. This supersedes earlier wiring-disclosure/assembly directions above.
