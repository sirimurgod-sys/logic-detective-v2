# CircuitCheck Stage 2 – Simulation, Test Vectors and Comparison

## Compatibility decision

Stage 2 uses the existing Stage 1 source API without modifying it:

- `Signal` is a frozen, ordered dataclass with a validated name.
- `GateType` contains `AND`, `NAND`, `OR`, `NOR`, `XOR`, `XNOR`, `NOT`, `BUF`, and `BUFF`.
- `Gate` is an immutable primitive definition with one output and ordered inputs.
- `Circuit` validates and indexes the graph and exposes its topological order.
- `BenchParser` returns validated `Circuit` instances.

No Stage 1 Python source file is changed by Stage 2.

## Implemented functionality

1. **Gate logic:** evaluates all nine supported primitives, including multi-input AND-family, OR-family, and parity XOR/XNOR operations. Values are strict Python booleans.
2. **Circuit simulation:** evaluates every gate in `Circuit.topological_order` and returns immutable maps for all simulated signals and declared primary outputs.
3. **Exhaustive vectors:** enumerates every binary assignment in primary-input declaration order, subject to `max_vectors`.
4. **Random vectors:** `generate_random_test_vectors(circuit, num_vectors, seed=None)` samples unique assignments without replacement. A fixed integer seed reproduces both selection and order. Requests larger than the input space raise `TestVectorError`.
5. **Pattern vectors:** `generate_pattern_test_vectors(circuit)` emits all-zero, all-one, alternating, walking-1, and walking-0 patterns. Duplicate patterns at small input widths are removed while preserving first occurrence.
6. **Vector validation:** checks that every vector supplies exactly the circuit's primary inputs and simulates successfully.
7. **Golden outputs:** `generate_expected_outputs` simulates the reference circuit and associates its primary-output map with each source vector.
8. **Golden/faulty comparison:** `compare_circuits(reference, faulty, vectors)` applies the same validated vectors to both circuits, compares primary outputs by signal name, and returns passing and failing cases. Each case preserves its input vector, expected outputs, actual outputs, and mismatching output signals. Both circuits must have matching primary-input and primary-output signal sets; declaration order may differ.
9. **Structural backtracing:** the separate `circuitcheck.tracing` package traces backward from a primary output or known signal. A comparison case's `mismatching_outputs` can be passed to `Backtracer.trace_output` for structural fan-in inspection.

## Public simulation API

```python
from circuitcheck import BenchParser
from circuitcheck.simulation import (
    CircuitSimulator,
    compare_circuits,
    generate_expected_outputs,
    generate_pattern_test_vectors,
    generate_random_test_vectors,
    generate_test_vectors,
)

reference = BenchParser.parse_file("datasets/samples/half_adder.bench")
vectors = generate_test_vectors(reference)
expected = generate_expected_outputs(reference, vectors)
random_vectors = generate_random_test_vectors(reference, 3, seed=42)
pattern_vectors = generate_pattern_test_vectors(reference)

# `faulty` is another validated Circuit with the same input/output signal names.
comparison = compare_circuits(reference, faulty, vectors)
print(comparison.passed_count, comparison.failed_count)
for case in comparison.failed_cases:
    print(case.vector.as_dict(), case.expected_outputs,
          case.actual_outputs, case.mismatching_outputs)
```

## Validation and determinism

- Input-vector order follows primary-input declaration order.
- Exhaustive enumeration uses `False` then `True` for each input.
- Random generation is without replacement and deterministic for a fixed seed.
- Pattern generation has a documented deterministic order and removes duplicates.
- Simulation follows the circuit's stable topological order.
- Output maps follow the circuit's primary-output declaration order.
- Missing, unexpected, duplicate, or non-boolean assignments are rejected.
- Random vector counts must be non-negative integers; excessive requests are rejected.

## Deliberate Stage 2 boundaries

Stage 2 does not implement fault injection, critical-path tracing, suspect intersection, controllability/observability ranking, diagnostic distinguishing vectors, fault diagnosis, automatic repair, or fresh-vector repair verification. Structural backtracing is not a diagnosis result. These belong to later stages in the agreed methodology.
