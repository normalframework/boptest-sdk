# Single-room example qualification

Local runs on December 2–3, 2026 used BOPTEST v0.9.0, source
`9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`, with the separately documented modern worker/cleanup patch.
This is bounded example qualification, not NF station transport, generated-JavaScript conformance or site calibration.

| Actual experiment | Result |
|---|---|
| Coupled G36 case | 20 heat-hold steps, 20 active-zero steps and release, all 60 s. Room temperature rose 8.604 K under heat and fell 5.953 K under zero hold. |
| Plain thermostat case | 10 setpoint steps at 25°C heating / 31°C cooling and release, all 60 s. Room temperature rose 5.356 K. |
| Native shutdown and archived reports, both cases | EnergyPlus completed successfully with zero warnings/severe errors in these short runs. The executed FMU in each archive matched its staged hash; final reports were stored before directory removal. |
| Browser UI, G36 case | 40 manually initiated minute steps, 4.014 K temperature rise and all command echoes checked. Displayed 24.0°C at 2400 s matched the API. Release/stop passed with no browser errors. |
| Independent parent UI run from packaged SDK source | Repeated the 40-step run with the same display/API agreement and successful stop. |
| Continuous Run and Stop, G36 browser | After 40 manual steps, Run completed three more verified minutes. Stop restored the initialized setpoints on the 44th advance and ended the session. No further advance was observed during the 1.2-second post-stop check. |

Evaluated artifact hashes:

- G36: `182cc60f87eec7c53019e2eda8356236b45ac088a0a1d17bfacd998f8a1b3d61`.
- Plain: `54787d0ecee421eda17e04b86077ceeaa9280757de014de05de23ad785996e73`.

These identify evaluated local artifacts, not downloadable binaries or byte-identical compiler output guarantees.
Rebuild the pinned sources and record your own hashes. The plain UI profile shares bindings/offline coverage;
its model was tested through REST separately from the G36 browser run.

## Regression evidence and corrected failures

Python unit tests cover client/bridge, graph, manifest and scoring behavior. Offline browser tests use a fake API
for units, bounds, missing values, ambiguous advance, clock, startup cancellation and cleanup/retry. They are not
real-engine tests. The worker build also executes the complete patched upstream cleanup method against fake
storage, opening the actual archive to verify its relative object key, final report and cleanup order.

Actual compiled Modelica tests cover thermostat hysteresis and both variants' command ownership. An initial
plant-based hold assertion was invalid because cooling crossed its off threshold; fixed-input Modelica now tests
latch hold, while coupled tests retain switching/ownership checks. No Python controller replica supplies that proof.

The stock worker's older GLIBC could not load this OMC export. Missing runtime files/resources and premature
native-directory deletion were exposed during integration. Early archive path/key revisions also failed upload.
Those runs remain failures. The modern image, explicit model resources, SHA-guarded cleanup patch and full-caller
regression address them. An HTTP stop acknowledgment alone was not counted as clean engine acceptance.

The model is an EnergyPlus envelope with ideal sensible HVAC, not detailed RTU/heat-pump curves. The plain
controller is a baseline; the G36 block is a library zone subsequence, not all Guideline 36 sequences. Old annual
psychrometric diagnostics remain unresolved for annual claims. Broader NF/Alfalfa replacement gates remain open.
See [model time and fidelity](MODEL_TIME_AND_FIDELITY.md). Raw operational receipts, screenshots, credentials,
station inventory and compiled FMUs are excluded from Git/build contexts.
