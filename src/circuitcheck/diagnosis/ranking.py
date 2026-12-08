"""Simplified SCOAP-inspired combinational controllability/observability ranking."""
from dataclasses import dataclass
import math

from circuitcheck.core import Circuit, Gate, GateType, Signal


@dataclass(frozen=True, slots=True)
class GateRanking:
    gate: Gate
    controllability_0: float
    controllability_1: float
    observability: float
    score: float
    rank: int = 0


def _parity_cost(gate: Gate, desired_parity: int,
                 cc0: dict[Signal, float], cc1: dict[Signal, float]) -> float:
    """Minimum sum cost to set XOR input parity, using linear-time DP."""
    costs = [0.0, math.inf]
    for signal in gate.inputs:
        next_costs = [math.inf, math.inf]
        for parity in (0, 1):
            next_costs[parity] = min(
                costs[parity] + cc0[signal],
                costs[1 - parity] + cc1[signal],
            )
        costs = next_costs
    return costs[desired_parity] + 1.0


def _controllability(gate: Gate, desired: bool,
                     cc0: dict[Signal, float], cc1: dict[Signal, float]) -> float:
    kind = gate.gate_type
    zeros = [cc0[s] for s in gate.inputs]
    ones = [cc1[s] for s in gate.inputs]
    if kind is GateType.AND:
        return (sum(ones) if desired else min(zeros)) + 1.0
    if kind is GateType.NAND:
        return (min(zeros) if desired else sum(ones)) + 1.0
    if kind is GateType.OR:
        return (min(ones) if desired else sum(zeros)) + 1.0
    if kind is GateType.NOR:
        return (sum(zeros) if desired else min(ones)) + 1.0
    if kind is GateType.XOR:
        return _parity_cost(gate, int(desired), cc0, cc1)
    if kind is GateType.XNOR:
        return _parity_cost(gate, int(not desired), cc0, cc1)
    if kind is GateType.NOT:
        return (cc0 if desired else cc1)[gate.inputs[0]] + 1.0
    if kind in {GateType.BUF, GateType.BUFF}:
        return (cc1 if desired else cc0)[gate.inputs[0]] + 1.0
    return math.inf


def _observability_side_cost(gate: Gate, input_index: int,
                             cc0: dict[Signal, float], cc1: dict[Signal, float]) -> float:
    """Cost to sensitise this gate from one input to its output."""
    kind = gate.gate_type
    side = [signal for i, signal in enumerate(gate.inputs) if i != input_index]
    if kind in {GateType.AND, GateType.NAND}:
        return sum(cc1[s] for s in side) + 1.0
    if kind in {GateType.OR, GateType.NOR}:
        return sum(cc0[s] for s in side) + 1.0
    if kind in {GateType.XOR, GateType.XNOR, GateType.NOT, GateType.BUF, GateType.BUFF}:
        return sum(min(cc0[s], cc1[s]) for s in side) + 1.0
    return math.inf


def rank_gates(circuit: Circuit, candidates: tuple[Gate, ...] | list[Gate] | None = None) -> tuple[GateRanking, ...]:
    """Calculate low-cost controllability/observability heuristics (lower is easier).

    This is SCOAP-inspired, not a complete SCOAP implementation. Gate-local
    controllability uses standard primitive recurrences; XOR parity uses a
    dynamic program to avoid enumerating all input combinations.
    """
    cc0: dict[Signal, float] = {s: 1.0 for s in circuit.primary_inputs}
    cc1: dict[Signal, float] = {s: 1.0 for s in circuit.primary_inputs}
    for gate in circuit.topological_order:
        cc0[gate.output] = _controllability(gate, False, cc0, cc1)
        cc1[gate.output] = _controllability(gate, True, cc0, cc1)
    co: dict[Signal, float] = {s: math.inf for s in cc0}
    for output in circuit.primary_outputs:
        co[output] = 0.0
    for gate in reversed(circuit.topological_order):
        output_co = co.get(gate.output, math.inf)
        if math.isinf(output_co):
            continue
        for index, input_signal in enumerate(gate.inputs):
            candidate = output_co + _observability_side_cost(gate, index, cc0, cc1)
            co[input_signal] = min(co.get(input_signal, math.inf), candidate)
    selected = tuple(candidates) if candidates is not None else tuple(circuit.gates)
    raw = []
    for gate in selected:
        if gate not in circuit.gates:
            raise ValueError(f"Candidate gate {gate.output} is not part of circuit")
        c0, c1, observability = cc0[gate.output], cc1[gate.output], co.get(gate.output, math.inf)
        score = min(c0, c1) + observability
        raw.append((gate, c0, c1, observability, score))
    raw.sort(key=lambda item: (item[4], item[0].output.name))
    return tuple(GateRanking(*item, rank=index + 1) for index, item in enumerate(raw))
