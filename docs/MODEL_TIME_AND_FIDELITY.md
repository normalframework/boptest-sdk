# One-minute control and model fidelity

## What the small coupled example actually models

`examples/single-zone-spawn/SingleZoneLab.mo` couples an EnergyPlus envelope to a Modelica zone/control model
through Spawn. HVAC is ideal sensible heat/cooling, with fixed capacity, heating efficiency, cooling COP and fan
load. It does not model an RTU refrigerant circuit, compressor cycling losses, ventilation or detailed equipment
performance curves. Those require additional physical components and measured/design parameters.

The source IDF explicitly sets:

| Setting | This example |
|---|---|
| `Timestep` | 60 per hour: one-minute zone/envelope intervals |
| `HeatBalanceAlgorithm` | `ConductionTransferFunction` |
| Inside surface convection | `TARP` |
| Outside surface convection | `DOE-2` |
| Floor boundary | Adiabatic; no ground-temperature model is being qualified |
| Other envelope surfaces | Four outdoor walls and one outdoor roof |

These are retained example choices, not a claim of universal best settings. CTF models sensible conduction;
moisture storage, phase change and other specialized constructions need suitable algorithms and material data.
Changing an algorithm without those inputs is not a calibration method. See the version-matched
[EnergyPlus 9.6 simulation-parameter reference](https://bigladdersoftware.com/epx/docs/9-6/input-output-reference/group-simulation-parameters.html).

## Three different clocks

1. BOPTEST's communication/control step is 60 simulated seconds. Each client verifies the returned model-time delta.
2. The IDF's `Timestep,60` sets the zone/envelope grid. Modelica/FMU integration and event handling can perform
   internal work between communication points; a 60-second API step is not a promise of a single solver evaluation.
3. Wall-clock pacing is separate. Accelerated office runs request successive model steps as soon as each finishes.
   A real-time NF hook needs a clock owner and measured timing; sleeping or speeding up the browser does not
   synchronize a real-time hook with an accelerated plant.

Weather can be interpolated by the engine at sub-hourly timesteps; resampling hourly CSV output into minute rows
does not create a minute-resolution dynamic simulation. Validate native model-time samples and controller events.
The EnergyPlus reference above explains its zone and variable HVAC-system timesteps; the coupled stack also follows
the [Buildings 9.1.1 Spawn conventions](https://simulationresearch.lbl.gov/modelica/releases/v9.1.1/help/Buildings_ThermalZones_EnergyPlus_9_6_0_UsersGuide.html).

## Before engineering or field claims

Record exact model/weather/parameter hashes, controller variant, warmup, solver settings and runtime versions.
Check raw trajectories, energy balance, control saturation, timestep sensitivity and all warning/error files.
For step-size sensitivity, vary the supported internal solver/envelope settings while holding the control experiment
fixed; retain both configurations and compare physical results rather than smoothing displayed traces.

The coupled annual seed previously emitted psychrometric/nonconvergence diagnostics. A short command/temperature
test does not clear that annual-run issue. Do not suppress warnings, increase numerical tolerances just to pass,
or label a generic model a calibrated building twin. End-sample power integration is approximate unless the actual
model provides interval-average power or an energy accumulator with known meter boundaries.
