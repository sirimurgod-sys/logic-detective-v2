"""Truth-table evaluation for the gate primitives supported by Stage 1."""

from collections.abc import Sequence

from circuitcheck.core import Gate, GateType


class GateEvaluationError(ValueError):
    """Raised when a gate cannot be evaluated from the supplied values."""


def evaluate_gate(gate: Gate, input_values: Sequence[bool]) -> bool:
    """Evaluate ``gate`` from input values in the same order as ``gate.inputs``.

    Values must be actual booleans. This deliberately rejects integers such as
    0 and 1 so malformed or partially encoded test data is not silently used.
    """
    if len(input_values) != len(gate.inputs):
        raise GateEvaluationError(
            f"Gate {gate.output} expects {len(gate.inputs)} input value(s), "
            f"received {len(input_values)}"
        )
    if any(type(value) is not bool for value in input_values):
        raise GateEvaluationError("Gate input values must be booleans")

    gate_type = gate.gate_type
    if gate_type is GateType.AND:
        return all(input_values)
    if gate_type is GateType.NAND:
        return not all(input_values)
    if gate_type is GateType.OR:
        return any(input_values)
    if gate_type is GateType.NOR:
        return not any(input_values)
    if gate_type is GateType.XOR:
        return sum(input_values) % 2 == 1
    if gate_type is GateType.XNOR:
        return sum(input_values) % 2 == 0
    if gate_type is GateType.NOT:
        return not input_values[0]
    if gate_type in {GateType.BUF, GateType.BUFF}:
        return input_values[0]
    raise GateEvaluationError(f"Unsupported gate type: {gate_type!r}")
