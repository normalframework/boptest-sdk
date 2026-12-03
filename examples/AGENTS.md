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
- Keep the `thermostat` example compact: room temperature, one heat setpoint, Start, Step 1 minute, Run and Stop, with concise status/model time. Show connection failures inline. Run repeats validated one-minute advances with a one-second wall-time gap; Stop cancels scheduling and waits for an in-flight advance before cleanup. The 60 dots repeat per simulated hour; teal marks the latest confirmed minute and amber a pending request. They are progress indicators, not a finite horizon or controller trace.
- Small persisted theme and °C/°F display toggles are allowed. Temperature commands and model calculations remain SI/K; changing display preferences must not add simulation requests or change the canonical Kelvin setpoint.
- The separate read-only algorithm page has three source views: Modelica code (`SingleZoneLab.mo` and `WrappedSingleZone.mo`), the native upstream G36 CDL diagram and source, and the plain `ThermostatHysteresis.mo` source. The G36 image is a static library diagram, not live animation. Open the page in a new tab so the thermostat session remains open. Keep source/provenance/license links in collapsed About. Do not add an assembly redraw, live internal-state instrumentation, or controller activity animation to this example.
- The browser algorithm viewer is not a Modelica editor. Use native Modelica tooling (OMEdit) for block placement, connections or equation edits; rebuild and qualify a changed model before replacing a testcase.
- UI stack: dependency-light HTML/CSS/JavaScript and SVG, native upstream diagram assets, NF/OpenFDD theme/unit preferences. Backend: pinned upstream BOPTEST service, thin client, documented worker compatibility patch and qualified Modelica/Spawn/EnergyPlus FMUs. No JavaScript physics, duplicate session service or automatic recompilation from visual edits. Keep actual versions and source/license hashes with the assets; upgrade compatible toolchains through rebuild/qualification, not a blanket latest-version substitution.
- Show only validated model samples on the thermostat page. Algorithm code and the static CDL image are source material, not live telemetry. Unexposed CDL timer, latch or PI internal states remain unknown; never infer each block's activity from a final heating/cooling demand.
- Keep the thermostat in one compact responsive card with visible units and keyboard focus. For a future larger simulator only, use an equipment schematic beside an approximately 380 px instrument dock, stacking below 760 px. Do not add that layout to the minimal example.
- When another example needs an equipment schematic, draw its components with reusable SVG/HTML and connect them through project graph IDs and declared ports. Avoid a fixed layout or names belonging to one building. Animation indicates confirmed model state; decorative movement is not simulation evidence.

## Physics and integration requirements

1. Use upstream BOPTEST for selection, initialization, step configuration, advance, results and stop. A Modelica/Buildings model may couple an EnergyPlus envelope through Spawn. The UI is a thin client, not another physics engine or session coordinator. A fixed same-origin proxy is acceptable when required by browser CORS.
2. Keep the bare single-zone example usable without Normal Framework. NF integration is a separate client of the same model/API. Identify the actual testcase, FMU/build identity, compatible versions and qualification limits.
3. Building/equipment records, topology, point bindings, controller settings and capabilities belong in validated configuration. Site-specific models are custom engineering work; do not present a generic benchmark as a calibrated site twin.
4. Source all engineering values and curves from returned model results or explicitly identified measured/design data. Never reuse JavaScript random numbers, canned traces, relaxation equations or cosmetic interpolation as live plant physics. Label design, assumed, derived, command-echo and model-state values separately.
5. A one-minute step must request and verify 60 simulated seconds. Display simulation time separately from wall time. Permit one advance in flight; do not blindly retry an uncertain advance. Run schedules repeated advances; Stop cancels scheduling and handles release/cleanup.
6. Discover supported inputs, units and bounds. Show requested commands separately from accepted/applied values and physical feedback. Unsupported controls remain disabled. Preserve null/stale/fault status; never replace missing values with plausible numbers or zero.
7. Display actual returned samples against model time; do not fake a ticking temperature between steps. Keep detailed diagnostics and qualification limits in the README/evidence files. The minimal UI needs only concise connection/error status.
8. Use HTML/CSS/JavaScript with minimal dependencies. Keep credentials out of browser code and Git. Simulation controls never write to real HVAC; field operation requires a separate authorized integration.

## Acceptance evidence

Demonstrate real initialization, minute stepping, a bounded override, physical response, release and stop. Test a disconnected backend, missing observations, rejected commands and an ambiguous timeout. A constant-temperature fake with successful echoes must not pass a physical-response check. Capture the rendered desktop/mobile UI and correlate visible values with the actual API result. Record PASS/FAIL/NOT RUN honestly; attractive graphics alone prove nothing about the model.

## Current UI

The thermostat retains its bare controls plus Run and the repeating minute-step dots. Algorithm inspection is a separate source-only page, opened in another tab. Its three tabs show Modelica code, the native static CDL diagram/source and plain thermostat code. Keep provenance hashes and license links in collapsed About; do not add a live assembly trace or browser model editor.
