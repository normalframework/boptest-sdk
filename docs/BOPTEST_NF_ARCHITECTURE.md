# BOPTEST and Normal Framework integration

The selected runtime uses upstream BOPTEST REST directly. BOPTEST owns testcase selection, worker queue and status,
initialization and warmup, step configuration, input and measurement metadata, simulation advances, result/KPI
storage, and session stop. A separate SDK HTTP session coordinator would duplicate that lifecycle and is not shipped.

The NF repository owns its graph-binding and safety adapter over those endpoints. It is responsible for stable graph,
model and controller identities; binding graph points to BOPTEST ports; checking the connected BOPTEST version and
actual input metadata; unit and effective-range validation; single-writer control; sequence and simulation-time
checks; nullable observation quality; and fail-closed handling of ambiguous advances. It must not create a second
simulation session API, worker queue, or fake-physics fallback.

`project_model.graph` is the SDK's pure graph validation and identity helper. The optional `boptest_bridge` package is
a BACnet façade for clients that need a BOPTEST testcase exposed as a BACnet device. It does not coordinate NF REST
sessions.

The retired `unified_sim` HTTP service, its Docker/Compose files and tests, and the experimental native EnergyPlus
worker were moved out of this repository. Their preserved source and relocation hashes are in the local migration
work directory at `prototypes/sdk/`. They are historical review material and are not a deployment path.
