"""Gate-input-pin stuck-at fault model for single-gate multi-fault diagnosis.

A pin fault changes the value delivered to one input pin of one gate only.
It does not force the shared source net, so other fanout branches are
unaffected. This is intentionally distinct from a logical-net stuck-at fault.
"""
from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations, product
from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import Any

from circuitcheck.core import Circuit, Signal
from circuitcheck.simulation import SimulationError, SimulationResult
from circuitcheck.simulation.logic import evaluate_gate


@dataclass(frozen=True, order=True, slots=True)
class GatePinFault:
    """A stuck-at defect on one ordered input pin of a particular gate."""

    gate_output: str
    pin_index: int
    value: int

    def __post_init__(self) -> None:
        if not isinstance(self.gate_output, str) or not self.gate_output.strip():
            raise ValueError("gate_output must be a non-empty signal name")
        if isinstance(self.pin_index, bool) or not isinstance(self.pin_index, int) or self.pin_index < 0:
            raise ValueError("pin_index must be a non-negative integer")
        if type(self.value) is not int or self.value not in (0, 1):
            raise ValueError("stuck-at value must be integer 0 or 1")

    @property
    def label(self) -> str:
        return f"{self.gate_output}[pin{self.pin_index}]:SA{self.value}"


@dataclass(frozen=True, slots=True)
class GatePinFaultHypothesis:
    """One candidate containing one or more distinct faulty pins of one gate."""

    label: str
    gate_output: str
    faults: tuple[GatePinFault, ...]

    def __post_init__(self) -> None:
        if not self.label:
            raise ValueError("hypothesis label must be non-empty")
        if not self.gate_output or not self.gate_output.strip():
            raise ValueError("gate_output must be non-empty")
        if not self.faults:
            raise ValueError("a hypothesis must contain at least one pin fault")
        if any(f.gate_output != self.gate_output for f in self.faults):
            raise ValueError("all faults in this hypothesis must target the same gate")
        indices = [f.pin_index for f in self.faults]
        if len(indices) != len(set(indices)):
            raise ValueError("a hypothesis cannot fault the same gate pin twice")


def generate_gate_pin_fault_hypotheses(
    circuit: Circuit,
    gate_output: str,
    *,
    max_simultaneous_faults: int = 2,
    max_hypotheses: int = 10_000,
) -> tuple[GatePinFaultHypothesis, ...]:
    """Generate SA0/SA1 combinations over the selected gate's input pins.

    Generation is deterministic, includes single-pin candidates as well as
    combinations up to the requested size, and stops at max_hypotheses.
    """
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a Circuit instance")
    if isinstance(max_simultaneous_faults, bool) or not isinstance(max_simultaneous_faults, int) or max_simultaneous_faults < 1:
        raise ValueError("max_simultaneous_faults must be an integer >= 1")
    if isinstance(max_hypotheses, bool) or not isinstance(max_hypotheses, int) or max_hypotheses < 1:
        raise ValueError("max_hypotheses must be an integer >= 1")

    gate = circuit.get_driver(gate_output)
    if gate is None:
        raise ValueError(f"No gate drives output net {gate_output!r}")
    if max_simultaneous_faults > len(gate.inputs):
        raise ValueError(
            f"max_simultaneous_faults={max_simultaneous_faults} exceeds "
            f"the {len(gate.inputs)} input pins on gate {gate_output!r}"
        )

    result: list[GatePinFaultHypothesis] = []
    for count in range(1, max_simultaneous_faults + 1):
        for selected_pins in combinations(range(len(gate.inputs)), count):
            for polarities in product((0, 1), repeat=count):
                faults = tuple(
                    GatePinFault(str(gate.output), pin, bit)
                    for pin, bit in zip(selected_pins, polarities)
                )
                label = " + ".join(f.label for f in faults)
                result.append(GatePinFaultHypothesis(label, str(gate.output), faults))
                if len(result) >= max_hypotheses:
                    return tuple(result)
    return tuple(result)


def simulate_gate_pin_faults(
    circuit: Circuit,
    input_values: Mapping[Signal | str, bool],
    faults: Iterable[GatePinFault],
) -> SimulationResult:
    """Simulate a circuit with one or more pin faults on exactly one gate.

    Pin indices refer to the order of inputs in the parsed BENCH gate. The
    original circuit and its Gate objects are never mutated.
    """
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a Circuit instance")
    if not isinstance(input_values, Mapping):
        raise TypeError("input_values must be a mapping")

    normalized: dict[Signal, bool] = {}
    for raw, value in input_values.items():
        signal = Signal(raw) if isinstance(raw, str) else raw
        if not isinstance(signal, Signal):
            raise SimulationError("Input keys must be Signal instances or strings")
        if signal in normalized:
            raise SimulationError(f"Duplicate input assignment for {signal}")
        if type(value) is not bool:
            raise SimulationError(f"Input value for {signal} must be a boolean")
        normalized[signal] = value

    expected = set(circuit.primary_inputs)
    supplied = set(normalized)
    if expected != supplied:
        missing = sorted(s.name for s in expected - supplied)
        extra = sorted(s.name for s in supplied - expected)
        details = []
        if missing:
            details.append("missing: " + ", ".join(missing))
        if extra:
            details.append("unexpected: " + ", ".join(extra))
        raise SimulationError("Primary-input assignment mismatch (" + "; ".join(details) + ")")

    try:
        fault_list = tuple(faults)
    except TypeError as exc:
        raise SimulationError("faults must be an iterable of GatePinFault values") from exc
    if not fault_list:
        raise SimulationError("At least one gate-pin fault is required")

    if any(not isinstance(fault, GatePinFault) for fault in fault_list):
        raise SimulationError("Each fault must be a GatePinFault")
    target_names = {fault.gate_output for fault in fault_list}
    if len(target_names) != 1:
        raise SimulationError("This model supports faults within one gate per hypothesis")
    target_name = next(iter(target_names))
    target_gate = circuit.get_driver(target_name)
    if target_gate is None:
        raise SimulationError(f"No gate drives output net {target_name!r}")

    forced: dict[int, bool] = {}
    for fault in fault_list:
        if fault.pin_index >= len(target_gate.inputs):
            raise SimulationError(
                f"Pin index {fault.pin_index} is outside gate {target_name!r} "
                f"with {len(target_gate.inputs)} input pins"
            )
        if fault.pin_index in forced:
            raise SimulationError(
                f"Multiple faults target pin {fault.pin_index} of gate {target_name!r}"
            )
        forced[fault.pin_index] = bool(fault.value)

    values = dict(normalized)
    for gate in circuit.topological_order:
        gate_inputs = [values[signal] for signal in gate.inputs]
        if str(gate.output) == target_name:
            gate_inputs = [
                forced.get(index, value)
                for index, value in enumerate(gate_inputs)
            ]
        values[gate.output] = evaluate_gate(gate, gate_inputs)

    outputs = {signal: values[signal] for signal in circuit.primary_outputs}
    return SimulationResult(
        signal_values=MappingProxyType(values),
        output_values=MappingProxyType(outputs),
    )
