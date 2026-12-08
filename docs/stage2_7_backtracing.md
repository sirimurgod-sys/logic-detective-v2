# CircuitCheck Stage 2.7 – Backward Signal Tracing

## Purpose

Provide deterministic structural backtracing from a declared primary output
(or another known circuit signal) through its driving gates toward primary
inputs. This supplies the structural traversal capability required by the
project's TRACE phase without prematurely implementing fault diagnosis.

## Design

- Uses the existing `Circuit.get_driver()` and Stage 1 `Signal`/`Gate` types.
- Does not modify Stage 1 classes, parser, validation, or topological ordering.
- Traverses each gate's input signals in their declared order.
- Uses visited-signal and visited-gate sets so shared fan-in is not duplicated.
- Returns immutable `BacktraceStep` and `BacktraceResult` records.
- Reports depth and parent signal for each first-visited signal.
- Supports declared-output tracing and general known-signal tracing.
- Rejects unknown signals and non-output targets for `trace_output`.

## Public API

```python
from circuitcheck.tracing import (
    BacktraceError,
    BacktraceResult,
    BacktraceStep,
    Backtracer,
)
```

`Backtracer(circuit).trace_output("Y")` requires `Y` to be a declared primary
output. `trace_signal("N1")` accepts any signal known to the validated circuit.
The result contains `target`, `steps`, `gates`, and `primary_inputs`; its
`signals` property returns signals in first-visit order.

## Interpretation and limits

The result is a structural transitive fan-in cone. It is not a unique path when
branches exist, and shared signals are represented once. The first-discovery
parent/depth metadata is deterministic. It does not use simulation values,
observed faulty outputs, or fault models to eliminate branches. It is therefore
not yet value-aware fault tracing, candidate ranking, or diagnosis.

## Verification

Tests cover Half Adder and Full Adder output cones, internal-signal tracing,
primary-input terminals, shared fan-in, invalid targets, unknown signals, and
parent/depth metadata. The combined test command is `PYTHONPATH=src pytest -q`.

## Stage 2 comparison integration

`compare_circuits(reference, faulty, vectors)` returns one comparison record per
input vector. For each failed record, `mismatching_outputs` contains the exact
primary-output signals that differ. These signals can be passed individually to
`Backtracer(reference).trace_output(signal)` to obtain their structural upstream
fan-in cones. This is only structural tracing: it does not select a faulty gate,
intersect suspects across tests, or perform diagnosis.
