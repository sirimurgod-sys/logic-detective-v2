# CircuitCheck – Stage 1 implementation strategy

## Purpose

Stage 1 establishes the structural foundation and a strict parser for the supported
combinational BENCH subset. It does not implement simulation, test-vector generation,
fault diagnosis, repair, or a GUI.

The project-level methodology remains:

**DETECT → TRACE → RANK → DISTINGUISH → DIAGNOSE → REPAIR → VERIFY**

## Data model

- `Signal` is an immutable, validated, case-sensitive signal identifier.
- `Gate` is an immutable primitive definition with a `GateType`, one output, and
  ordered input signals.
- `Circuit` owns primary inputs, primary outputs, and gate definitions. It builds
  driver and dependent-gate indexes and a topological execution order.

The driver index supports locating the gate that drives a signal. The dependent
index supports forward structural queries. `fanin_cone()` provides the structural
backward traversal needed by future failure-driven tracing. `copy()` and
`replace_gate()` provide an independent candidate-circuit path without mutating
the original circuit.

## Parser and validation

The parser accepts `INPUT`, `OUTPUT`, and the nine supported gate types. It accepts
blank lines, leading `*` comments, `#` comments, whitespace variations, unary gates,
and two-or-more-input gates for AND/NAND/OR/NOR/XOR/XNOR.

The parser rejects malformed statements, invalid identifiers, duplicate declarations,
duplicate drivers, primary-input driver collisions, undefined gate inputs,
undriven outputs, invalid arity, unsupported gates, and combinational cycles.
Topological ordering is calculated independently of source definition order.

## Supported subset and limitations

Identifiers match `[A-Za-z_][A-Za-z0-9_]*` and are case-sensitive.
Constants, buses, hierarchy, sequential elements, general Verilog RTL, and
non-listed BENCH extensions are unsupported. The parser does not evaluate logic.

## Future compatibility

The structural indexes support backward cone traversal and dependent-gate lookup.
The topological order is suitable for a future simulator. Independent circuit copies
support candidate hypotheses and distinguishing-vector experiments. Fault-injection
ground truth is deliberately absent from the circuit model and must remain separate
from diagnostic inputs in later stages.

## Stage boundary

No simulation, vector generation, ranking, diagnosis, fault injection, repair, or
re-verification algorithms are included in this stage.
