"""Single-gate substitution fault injection, used for demos and for testing the tool.

The Logic Detective's fault model is *one gate whose type has been replaced by
another arity-compatible type* (for example NAND -> NOR). This module creates
exactly those faults so the diagnosis pipeline can be checked against a known
ground truth.
"""

import random
from collections.abc import Iterable

from circuitcheck.core import Circuit, GateType, Signal
from circuitcheck.diagnosis.hypotheses import (
    FaultHypothesis,
    generate_gate_substitution_hypotheses,
)
from circuitcheck.simulation import (
    compare_circuits,
    generate_random_test_vectors,
    generate_test_vectors,
)


def parse_gate_type(name: str) -> GateType:
    """Convert text such as ``"nor"`` to a GateType, with a helpful error."""
    try:
        return GateType(name.strip().upper())
    except ValueError:
        valid = ", ".join(kind.value for kind in GateType)
        raise ValueError(f"Unknown gate type '{name}'. Valid types: {valid}") from None


_SAME_FUNCTION = {GateType.BUF, GateType.BUFF}


def enumerate_single_faults(circuit: Circuit) -> tuple[FaultHypothesis, ...]:
    """Every arity-compatible single-gate substitution of every gate.

    BUF and BUFF are the same function, so swapping one for the other is not a
    fault and is left out.
    """
    return tuple(
        fault for fault in generate_gate_substitution_hypotheses(circuit, circuit.gates)
        if not ({fault.original_type, fault.replacement_type} <= _SAME_FUNCTION)
    )


def inject_gate_substitution(
    golden: Circuit, gate_output: str | Signal, replacement: GateType | str
) -> tuple[Circuit, FaultHypothesis]:
    """Return ``(faulty_circuit, fault)`` with one gate's type replaced.

    ``golden`` is never modified. The replacement must be arity-compatible and
    different from the gate's current type.
    """
    signal = Signal(gate_output) if isinstance(gate_output, str) else gate_output
    gate = golden.get_driver(signal)
    if gate is None:
        raise ValueError(f"No gate drives signal '{signal}'")
    kind = parse_gate_type(replacement) if isinstance(replacement, str) else replacement
    for fault in generate_gate_substitution_hypotheses(golden, [gate]):
        if fault.replacement_type is kind:
            return fault.apply(golden), fault
    raise ValueError(
        f"Cannot replace {gate.gate_type.value} gate '{signal}' with {kind.value}: "
        "the replacement must differ from the current type and have a compatible arity"
    )


def random_fault(
    golden: Circuit, *, seed: int | None = None, require_detectable: bool = True,
    max_exhaustive_inputs: int = 14,
) -> tuple[Circuit, FaultHypothesis]:
    """Pick a random single-gate fault, by default one that changes the outputs.

    With at most ``max_exhaustive_inputs`` inputs, detectability is decided
    exhaustively. Larger circuits are screened with 1024 random vectors instead,
    so the fault is very likely, not certainly, detectable.
    """
    rng = random.Random(seed)
    faults = list(enumerate_single_faults(golden))
    if not faults:
        raise ValueError("The circuit has no gates to fault")
    rng.shuffle(faults)
    if not require_detectable:
        fault = faults[0]
        return fault.apply(golden), fault
    exhaustive = len(golden.primary_inputs) <= max_exhaustive_inputs
    if exhaustive:
        screen = generate_test_vectors(golden, max_vectors=1 << len(golden.primary_inputs))
    else:
        screen = generate_random_test_vectors(golden, 1024, seed=rng.randrange(1 << 30))
    for fault in faults:
        faulty = fault.apply(golden)
        if compare_circuits(golden, faulty, screen).failed_count:
            return faulty, fault
    raise ValueError("Every single-gate substitution leaves this circuit's outputs unchanged")


def functionally_equivalent(a: Circuit, b: Circuit, *, max_inputs: int = 16) -> bool:
    """Exhaustive input/output equivalence of two circuits with identical interfaces."""
    if len(a.primary_inputs) > max_inputs:
        raise ValueError(
            f"Exhaustive equivalence needs 2^{len(a.primary_inputs)} vectors; "
            f"limit is 2^{max_inputs}"
        )
    vectors = generate_test_vectors(a, max_vectors=1 << max_inputs)
    return compare_circuits(a, b, vectors).failed_count == 0


def structural_differences(golden: Circuit, other: Circuit) -> tuple[str, ...]:
    """Net-by-net description of how ``other`` differs from ``golden``.

    This is an oracle for cross-checking and demos only: it needs both netlists
    to use identical net names, and it is *not* how the diagnosis works.
    """
    differences: list[str] = []
    golden_drivers = {gate.output: gate for gate in golden.gates}
    other_drivers = {gate.output: gate for gate in other.gates}
    for output in sorted(set(golden_drivers) | set(other_drivers), key=str):
        left, right = golden_drivers.get(output), other_drivers.get(output)
        if left == right:
            continue
        if left is None:
            differences.append(f"{output}: extra gate {right.gate_type.value}")
        elif right is None:
            differences.append(f"{output}: gate missing ({left.gate_type.value})")
        elif left.inputs != right.inputs:
            differences.append(f"{output}: inputs rewired")
        else:
            differences.append(f"{output}: {left.gate_type.value} -> {right.gate_type.value}")
    return tuple(differences)


def faults_as_labels(faults: Iterable[FaultHypothesis]) -> list[str]:
    return [fault.label for fault in faults]
