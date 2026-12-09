# CircuitCheck – Stages 1, 2, 3 and 4

**Automated Digital Circuit Verification, Diagnosis and Restricted Repair System**

Stage 1 delivers the foundational Python data model, strict BENCH parser, circuit
validation, structural indexes, and topological ordering. Stage 2 adds binary gate
evaluation, topological circuit simulation, exhaustive/random/pattern-based test-
vector generation, golden expected-output generation, golden/faulty circuit
comparison, and structural backtracing. Stage 3 adds lightweight single-gate
substitution diagnosis, suspect intersection, distinguishing-vector generation,
SCOAP-inspired ranking, evidence reporting, and restricted repair with fresh-vector
re-verification. A GUI and advanced/formal diagnosis remain future work.

The eventual methodology is:

**DETECT → TRACE → RANK → DISTINGUISH → DIAGNOSE → REPAIR → VERIFY**

## Requirements

- Windows 11 (64-bit)
- Python 3.12 or newer
- PowerShell
- Git (optional, for repository management)

No third-party runtime dependency is required. `pytest` is used for development tests.

## Repository layout

```text
CircuitCheck/
├── README.md
├── pyproject.toml
├── requirements.txt
├── .gitignore
├── src/circuitcheck/
│   ├── __init__.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── signal.py
│   │   ├── gate.py
│   │   └── circuit.py
│   ├── parser/
│   │   ├── __init__.py
│   │   └── bench_parser.py
│   ├── simulation/
│   │   ├── __init__.py
│   │   ├── logic.py
│   │   ├── simulator.py
│   │   ├── vectors.py
│   │   └── comparison.py
│   ├── tracing/
│   │   ├── __init__.py
│   │   └── backtracer.py
│   ├── diagnosis/
│   │   ├── __init__.py
│   │   ├── cpt.py
│   │   ├── hypotheses.py
│   │   ├── distinguishing_vectors.py
│   │   ├── ranking.py
│   │   ├── engine.py
│   │   └── report.py
│   ├── repair/
│   │   ├── __init__.py
│   │   └── engine.py
│   └── verification/
│       ├── __init__.py
│       └── final.py
├── tests/
│   ├── test_core.py
│   ├── parser/test_bench_parser.py
│   ├── simulation/
│   ├── tracing/
│   ├── diagnosis/
│   ├── repair/
│   └── test_stage5_verification.py
├── datasets/samples/
│   ├── half_adder.bench
│   └── full_adder.bench
└── docs/
    ├── implementation_strategy.md
    ├── stage2_implementation.md
    ├── stage2_7_backtracing.md
    ├── stage3_diagnosis.md
    ├── stage4_restricted_repair.md
    └── stage5_final_verification.md
```

## Windows 11 setup (PowerShell)

Open PowerShell in the repository root.

```powershell
py -3.12 --version
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

If PowerShell blocks virtual-environment activation, use this for the current
PowerShell process, then activate again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

Alternatively, install the test dependency directly:

```powershell
python -m pip install -r requirements.txt
```

## Run tests

```powershell
python -m pytest
```

Expected successful summary has all tests passing and ends with `passed`.
A failure reports the test name and assertion/exception details; investigate that
specific failure before proceeding.

## Quick parser usage

After installing the package in editable mode:

```powershell
python -c "from circuitcheck import BenchParser; c = BenchParser.parse_file('datasets/samples/half_adder.bench'); print([g.output.name for g in c.topological_order])"
```

Or create a small script:

```python
from circuitcheck import BenchParser

circuit = BenchParser.parse_file("datasets/samples/full_adder.bench")
print("Inputs:", [signal.name for signal in circuit.primary_inputs])
print("Outputs:", [signal.name for signal in circuit.primary_outputs])
print("Topological gate order:", [gate.output.name for gate in circuit.topological_order])
```

## BENCH subset

Supported declarations:

```text
INPUT(A)
OUTPUT(Y)
```

Supported gate assignments:

```text
Y = AND(A, B)
Y = NAND(A, B)
Y = OR(A, B)
Y = NOR(A, B)
Y = XOR(A, B)
Y = XNOR(A, B)
Y = NOT(A)
Y = BUF(A)
Y = BUFF(A)
```

AND/NAND/OR/NOR/XOR/XNOR accept two or more inputs. NOT/BUF/BUFF require exactly
one input. Identifiers start with a letter or underscore and continue with letters,
digits, or underscores. Names are case-sensitive.

Blank lines, `*` comments, `#` comments, and whitespace variations are accepted.
Constants, buses, hierarchy, sequential elements, and general Verilog RTL are not
supported. Malformed statements are rejected rather than silently skipped.

## Core API

- `Signal(name)` validates and represents a net identifier.
- `Gate(gate_type, output, inputs)` creates a gate.
- `Circuit(primary_inputs, primary_outputs, gates)` validates the complete graph.
- `circuit.get_driver(signal)` returns the gate driving a signal, or `None`.
- `circuit.get_dependents(signal)` returns gates consuming a signal.
- `circuit.fanin_cone(signal)` returns the transitive gate fan-in cone.
- `circuit.topological_order` returns the validated gate execution order.
- `circuit.copy()` returns an independent circuit structure.
- `circuit.replace_gate(old_gate, replacement)` replaces one gate only if the
  resulting circuit remains valid and the output net is preserved.

## Scope boundary

Stage 1 is only the foundational architecture and BENCH parser. Stage 2 and Stage 3 extend this foundation in separate packages without changing
the Stage 1 circuit representation or BENCH parser interfaces.

## Stage 2 – Simulation and test vectors

Stage 2 adds simulation, vector generation and comparison as separate modules. The Stage 1 core model, BENCH parser, and their public interfaces remain unchanged.

### Stage 2 API

```python
from circuitcheck import BenchParser
from circuitcheck.simulation import (
    CircuitSimulator,
    generate_test_vectors,
    generate_expected_outputs,
    generate_random_test_vectors,
    generate_pattern_test_vectors,
    compare_circuits,
)

circuit = BenchParser.parse_file("datasets/samples/half_adder.bench")
result = CircuitSimulator.simulate(circuit, {"A": True, "B": False})
print({signal.name: value for signal, value in result.output_values.items()})

vectors = generate_test_vectors(circuit)
expected = generate_expected_outputs(circuit, vectors)
```

- `evaluate_gate(gate, input_values)` evaluates any Stage 1 supported gate.
- `CircuitSimulator.simulate(circuit, input_values)` evaluates all gates in the
  circuit's existing `topological_order` and returns immutable signal/output maps.
- Input assignments must include every primary input exactly once and use actual
  `bool` values; missing, unexpected, duplicate, or non-boolean assignments fail.
- `generate_test_vectors(circuit, max_vectors=65_536)` generates exhaustive binary
  vectors in primary-input declaration order. The limit prevents unbounded
  exponential generation; increase it explicitly when appropriate.
- `validate_test_vectors(circuit, vectors)` checks and simulates each vector.
- `generate_expected_outputs(circuit, vectors)` associates each vector with its
  expected primary-output values.
- `generate_random_test_vectors(circuit, num_vectors, seed=None)` generates
  unique random vectors without replacement; a fixed seed is reproducible.
- `generate_pattern_test_vectors(circuit)` generates all-zero, all-one,
  alternating, walking-1, and walking-0 patterns, removing duplicates.
- `compare_circuits(reference, faulty, vectors)` applies identical vectors to
  both circuits and records passing/failing cases, expected/actual outputs, and
  the exact primary outputs that mismatch. Both circuits must expose matching
  primary-input and primary-output signal sets.

Stage 2 does not implement fault injection, fault diagnosis, ranking, repair, or
repair verification. Comparison mismatch outputs can be passed to the existing
structural backtracer to inspect their upstream dependencies. Structural backtracing is included in Stage 2.7, but it does
not identify faulty gates or rank candidates. Those remain later project stages.

### Run the combined test suite

```powershell
python -m pytest
```

When running directly from a source checkout without installing the package, use
`$env:PYTHONPATH = "src"` before `python -m pytest` in PowerShell.

## Stage 2.7 – Backward structural tracing

Backward tracing is implemented as a separate `circuitcheck.tracing` package;
no Stage 1 source files or interfaces are changed.

```python
from circuitcheck import BenchParser
from circuitcheck.tracing import Backtracer

circuit = BenchParser.parse_file("datasets/samples/full_adder.bench")
trace = Backtracer(circuit).trace_output("COUT")
print("Trace gates:", [gate.output.name for gate in trace.gates])
print("Reached primary inputs:", [signal.name for signal in trace.primary_inputs])
```

- `Backtracer(circuit).trace_output(output)` traces from a declared primary output.
- `Backtracer(circuit).trace_signal(signal)` traces from any known circuit signal,
  including internal nets and primary inputs.
- `BacktraceResult.steps` records first-visit order, driver gate, depth, and the
  parent signal through which each signal was reached.
- `BacktraceResult.gates` lists the contributing gates in deterministic,
  depth-first order; `primary_inputs` lists reached primary inputs.
- Shared fan-in signals are visited once. Unknown signals and non-output targets
  passed to `trace_output` raise `BacktraceError`.

This operation returns a **structural fan-in cone**. It identifies logic that
can influence the selected signal; it does not determine whether any gate is
faulty, rank candidates, or establish causality from a failing test vector.
Those tasks remain in the later DETECT/TRACE/RANK/DIAGNOSE workflow.

## Stage 4 – Restricted automatic repair

Stage 4 adds a diagnosis-driven repair entry point. It consumes the Stage 3
ranked suspects, generates arity-compatible single-gate substitutions, evaluates
each candidate on an independent copy against the golden circuit, and requires
both training-vector and fresh-vector agreement. The original golden and faulty
circuits are preserved. Repair is accepted only when exactly one candidate
passes; ambiguous and unsupported outcomes are rejected.

```python
from circuitcheck.repair import repair_from_diagnosis

repair = repair_from_diagnosis(
    reference_circuit,
    faulty_circuit,
    diagnosis_result,
    training_vectors,
    fresh_vector_count=32,
    seed=2026,
)
if repair.accepted:
    repaired_circuit = repair.repaired_circuit
```

The result records the suspects considered, baseline mismatch count, candidate
outcomes, fresh verification vectors, and verification comparison. This is
sampled verification, not formal equivalence proof. See
[`docs/stage4_restricted_repair.md`](docs/stage4_restricted_repair.md).

## Stage 3 – Lightweight fault diagnosis

Stage 3 adds a transparent diagnosis layer over Stage 2 comparison evidence and
Stage 2.7 structural backtracing. It supports single-gate substitutions among
arity-compatible supported gate types.

```python
from circuitcheck.diagnosis import diagnose, render_diagnosis_report

result = diagnose(reference_circuit, faulty_circuit, test_vectors)
print(render_diagnosis_report(result))
print([hypothesis.label for hypothesis in result.remaining_hypotheses])
```

The diagnosis package provides:

- `run_cpt()` and `intersect_suspects()` for mismatch-seeded structural tracing
  and suspect intersection.
- `generate_gate_substitution_hypotheses()` for supported gate-substitution
  candidate models.
- `generate_distinguishing_vectors()` for bounded exhaustive, greedy selection
  of vectors that separate competing predicted output behaviours. This is a
  lightweight DTPG-inspired implementation, not industrial diagnostic ATPG.
- `rank_gates()` for simplified SCOAP-inspired controllability/observability
  ranking. It is not the complete SCOAP algorithm.
- `diagnose()` to integrate comparison, tracing, ranking, distinguishing-vector
  selection, and hypothesis assessment against observed faulty-circuit outputs.
- `render_diagnosis_report()` for evidence-based Markdown reporting. It can
  optionally include a repair result.

### Restricted repair and re-verification

```python
from circuitcheck.repair import attempt_repair

repair = attempt_repair(
    reference_circuit,
    faulty_circuit,
    suspect_signals=["n3"],
    training_vectors=test_vectors,
    fresh_vector_count=32,
    seed=2026,
)
if repair.accepted:
    repaired_circuit = repair.repaired_circuit
```

Repair is limited to one gate substitution per candidate. A candidate must
match the golden circuit on the training vectors and on unique fresh vectors
that are explicitly excluded from the training set. The system accepts a
repair only when exactly one candidate passes. If the training set already
covers the complete input space, no fresh unique vectors remain and repair is
not accepted by this sampled-verification workflow. Passing sampled vectors is
not a formal equivalence proof.

See [`docs/stage3_diagnosis.md`](docs/stage3_diagnosis.md) for algorithms,
assumptions, limitations, and the complete Stage 3 API. Stage 3 does not
implement multiple simultaneous fault solving, complete SCOAP, SAT-based
formal diagnosis, or sequential-circuit diagnosis.

## Stage 5 – Independent final system verification

Stage 5 adds a separate final holdout verification step after Stage 4 has
accepted a repair. It compares the repaired circuit against the golden
reference using caller-supplied vectors that are distinct from Stage 4's
recorded fresh verification vectors and Stage 4 training vectors.

```python
from circuitcheck.verification import (
    verify_repaired_circuit,
    render_final_verification_report,
)

final_result = verify_repaired_circuit(
    reference_circuit,
    repair_result,
    independent_holdout_vectors,
)
print(render_final_verification_report(final_result))
```

- Stage 5 refuses to verify a repair that Stage 4 did not accept.
- The final holdout set must be non-empty, contain unique complete input
  assignments, and not overlap Stage 4's training or fresh verification vectors.
- Every primary output is compared against the golden reference.
- A mismatch produces a failed final-verification result; it does not modify
  either circuit.
- The report records the number of checked, passed and failed vectors and
  per-vector output mismatch evidence.

Stage 5 is independent **sampled** verification, not a formal proof of
equivalence over all possible input combinations. For small circuits, exhaustive
verification is preferable when the complete input space can be tested with
vectors reserved for that purpose. Stage 4 records its training and fresh
verification vectors in `RepairResult`, allowing Stage 5 to enforce separation.

