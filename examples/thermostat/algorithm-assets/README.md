# Algorithm source assets

`g36-control-loops.png` is the native generated diagram from the Modelica Buildings 9.1.1 documentation,
not a redraw or live animation. `provenance.json` records its official URL and SHA-256.

The upstream `ControlLoops.mo` in `sources.json` was extracted from the verified Buildings v9.1.1
source archive used by this example. The other three sources match the committed local model files.
`test_algorithm_assets.py` checks their identities and catches local source/view drift.

Modelica Buildings Library copyright (c) 1998–2022 Modelica Association, IBPSA, The Regents of the
University of California through Lawrence Berkeley National Laboratory, and contributors.
See the included unmodified `Buildings-legal.html` for the license and notices.

The viewer is read-only. It does not export internal controller states, replace OMEdit, or establish
the source identity of a remote FMU. Internal-block highlighting would require qualified additional
model outputs and is not inferred from the heating/cooling boundary signals.
