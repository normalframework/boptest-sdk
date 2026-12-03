# Scope of the thermostat example

This change adds a small standalone browser client and a one-room model example. It is not a rewrite of the SDK
or NF application. NF remains the main graph-driven simulator product. The browser example must work without NF.

| Component | Decision | Responsibility |
|---|---|---|
| `app.py`, `boptest_bridge/core.py` | Keep | Optional BACnet client; retain its tested timeout, ownership, freshness and release behavior. |
| `project_model/graph.py` | Keep | Validate SDK project topology/bindings; no runtime or physics orchestration. |
| `tools/qualify.py` | Keep | Explicit qualification driver; never turn activity-only evidence into physical acceptance. |
| `tools/manifest.py` | Keep | Record observed versions, source/image identities and unverified qualification status honestly. |
| `tools/site_model_preflight.py` | Keep | Inventory site-model inputs/compiler requirements; not a model builder or fidelity certificate. |
| `examples/single-zone/run.py` | Keep | Bounded upstream BESTEST Air physical-response/release acceptance driver. |
| `examples/single-zone-spawn/` | Extend | EnergyPlus room envelope with Modelica/Buildings control and ideal sensible HVAC; source-first build. |
| Standalone thermostat UI | Add | Temperature, setpoint, heat/cool state, Start / Step 1 minute / Run / Stop; upstream REST only. |
| Existing upstream BOPTEST service | Keep | Sessions, queue/worker allocation, initialization, advance, results/KPIs and stop. |
| Experimental custom coordinator | Do not ship | Retained research outside the production path; no second session API. |
| Standalone alfalfa application | Retain pending gates | Required site cases/capabilities and acceptance must be replaced before archival. |

## Model/schema ownership

Upstream `/inputs` and `/measurements` own model signal names, model units and declared bounds. Human-reviewed
configuration supplies semantic equipment/role mappings; metadata alone cannot infer those roles reliably.
SDK `nf-project-graph/1` lives in `project_model/graph.py`. NF currently validates its own
`nf-boptest-project/1` model/map in `hooks/lib/sim/`; these are separate schemas, not a shared generated contract.
Do not claim otherwise or silently remap roles to hide drift. Any future schema consolidation needs a versioned
migration and cross-client fixtures; it is not required to render this independent thermostat.

## Qualification and deployment limits

- The upstream BESTEST Air case is a Modelica benchmark, not an EnergyPlus envelope case.
- The coupled example uses Spawn/EnergyPlus 9.6 and Buildings 9.1.1. Its ideal coils, fixed COP/efficiency and fan
  load do not supply detailed RTU/heat-pump, pump or chiller performance curves.
- The current worker/FMUs are qualified only where the exact Linux amd64 runtime is tested. Arm64 is not a
  supported target without a compatible rebuild and qualification; an edge client can call a remote simulation host.
- Source/config hashes identify what was configured. Record actual FMU hashes separately; use `unverified` when
  the remote service does not establish model identity. Calibration and field commissioning remain separate work.
