# Direct BOPTEST client contract

Applies to the Python BACnet bridge, CLI examples, NF JavaScript adapter and standalone browser client. This is
a client behavior contract over upstream BOPTEST, not a new service API. Existing implementations remain separate;
passing one implementation's tests does not prove another implementation conforms.

## Lifecycle and ownership

One client owns each allocated session. Select a new session, initialize it, discover metadata, set and read back
the step, then advance. Do not discover/reuse another client's session. Multiple clients require separate sessions
and sufficient upstream workers; clients must not implement a competing queue. Worker capacity and server-side
session timeouts govern allocation, not a promise of unlimited concurrency.

The pinned service also provides `select-async` and `GET /status/{testid}`. A browser can use those upstream
endpoints to obtain ownership immediately, wait for `Running` within its own deadline and cancel a queued
allocation with the normal stop endpoint. Status responses are JSON strings, not the usual payload envelope.
Do not build a second queue or rely on the server's synchronous-select wait as the client's timeout policy.

Expose initializing, running, fault and stopped states. Initialization may take minutes and has its own bounded,
longer timeout. Every request needs a bounded timeout. Browser AbortController bounds the whole request;
Python requests uses explicit connect/read bounds. Cancellation must stop a known allocated session. If select
times out before returning an ID, report unknown allocation and rely on upstream expiry/administration; do not retry
select blindly and claim the first allocation was cleaned up.

Start time is an explicit finite number of seconds from the beginning of the model year. Reject `now`, booleans,
null and other implicit conversions. Scenario initialization is a distinct explicitly selected path.

Pause only stops client scheduling. Release relinquishes an override; stop ends the owned session. Stop must
attempt upstream cleanup even if release fails, and surface cleanup failure separately from the original fault.
Upstream stop can return HTTP 200 plain text; do not require JSON for it. Page teardown cleanup is best effort,
never a guarantee: do not assume a browser can complete an asynchronous stop during tab/process termination.
Provide explicit Stop and retain upstream expiry as the fallback. No acknowledgment or unload-warning popup.

## Advance and observation invariants

1. Permit only one advance in flight. A manual client advances only on an explicit action; automatic pacing must
   honor its setting and be measured in model time separately from wall time.
2. A one-minute call must advance exactly 60 simulated seconds from the last accepted snapshot. A wrong/nonfinite
   time, failed/malformed response or ambiguous timeout faults the client; do not retry that advance blindly.
3. Publish values from the response of the advance that just completed, never the preceding packet. Missing,
   boolean, null or nonfinite observations are unavailable/faulted, not zero or a fresh copy of an earlier value.
4. Discover input/measurement names, units, minimum/maximum bounds and activation pairs before commanding them.
   Reject unsupported, nonfinite or out-of-range inputs before dispatch. Do not silently clamp commands. If a
   separate application deliberately narrows its operating range, record that policy explicitly.
5. A zero command is a real command with `_activate = 1`. Release uses `_activate = 0`; it is not an active zero.
   Check the returned echo where the model exposes one, and distinguish that echo from physical feedback.
6. A physical test requires measured response/excitation and stated thresholds. Successful echoes, a constant
   temperature fake or a replay are not live physics proof. Use `examples/single-zone/run.py` for its supported
   BESTEST Air case; coupled cases need their own actual signal bindings and physical acceptance.

## Identity, pins and UI transport

Assert runtime BOPTEST 0.9.0. Build from the pinned released submodule
`9b1610bf7a108826bb3d22c72bffd2d71d7bb0a9`; CI verifies that pin. Remote runtime version alone cannot prove its
source SHA or FMU bytes. Record testcase, configured binding identity, known FMU hash and unverified fields.
Upgrade only by explicitly reviewing a published release, changing pins, rebuilding and rerunning qualification.

The static UI may use a fixed same-origin proxy to resolve CORS. Keep the demo loopback-bound and credentials out
of browser files. Allow only the lifecycle/metadata endpoints the client uses and do not proxy an arbitrary
user-provided host. A shared or externally accessible deployment needs its own access-control design.

## Verification map

`tests/test_core.py` covers fresh publication, manual/automatic advancement, bounded calls, version/start/step
validation, active zero/release, input rejection, concurrent/ambiguous advance, stop text/failure and fault cleanup.
`tests/test_single_zone_example.py` rejects constant-temperature/zero-heat pseudo-success.
These are doubles, not real-model qualification. CLI and browser real-model receipts must name their actual model
and runtime. Browser-specific negative tests and rendered UI/API correlation are required before claiming UI acceptance.
Language-neutral shared transcript fixtures are a followup consolidation, not an already delivered test suite.
