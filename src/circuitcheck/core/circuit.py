"""Validated combinational circuit model and structural indexes."""

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Iterable, Mapping

from .gate import Gate
from .signal import Signal


@dataclass(slots=True)
class Circuit:
    """A combinational circuit with indexed drivers and topological ordering.

    Circuit instances own immutable Gate and Signal values and mutable
    collections. ``copy()`` creates an independent structural copy.
    """

    primary_inputs: list[Signal] = field(default_factory=list)
    primary_outputs: list[Signal] = field(default_factory=list)
    gates: list[Gate] = field(default_factory=list)
    _driver_by_signal: dict[Signal, Gate] = field(default_factory=dict, init=False, repr=False)
    _dependents_by_signal: dict[Signal, tuple[Gate, ...]] = field(default_factory=dict, init=False, repr=False)
    _topological_order: tuple[Gate, ...] = field(default=(), init=False, repr=False)

    def __post_init__(self) -> None:
        self.validate_and_index()

    @property
    def driver_by_signal(self) -> Mapping[Signal, Gate]:
        return dict(self._driver_by_signal)

    @property
    def topological_order(self) -> tuple[Gate, ...]:
        return self._topological_order

    def get_driver(self, signal: Signal | str) -> Gate | None:
        key = Signal(signal) if isinstance(signal, str) else signal
        return self._driver_by_signal.get(key)

    def get_dependents(self, signal: Signal | str) -> tuple[Gate, ...]:
        key = Signal(signal) if isinstance(signal, str) else signal
        return self._dependents_by_signal.get(key, ())

    def fanin_cone(self, signal: Signal | str) -> frozenset[Gate]:
        """Return all gates in the transitive fan-in cone of a signal."""
        start = Signal(signal) if isinstance(signal, str) else signal
        visited: set[Gate] = set()
        pending = [start]
        while pending:
            current = pending.pop()
            gate = self._driver_by_signal.get(current)
            if gate is None or gate in visited:
                continue
            visited.add(gate)
            pending.extend(gate.inputs)
        return frozenset(visited)

    def validate_and_index(self) -> None:
        """Validate the model, then rebuild driver/dependency indexes and order."""
        if len(set(self.primary_inputs)) != len(self.primary_inputs):
            raise ValueError("Duplicate primary input declaration")
        if len(set(self.primary_outputs)) != len(self.primary_outputs):
            raise ValueError("Duplicate primary output declaration")

        input_set = set(self.primary_inputs)
        output_set = set(self.primary_outputs)
        drivers: dict[Signal, Gate] = {}
        for gate in self.gates:
            if gate.output in drivers:
                raise ValueError(f"Duplicate gate output driver for signal '{gate.output}'")
            if gate.output in input_set:
                raise ValueError(
                    f"Primary input '{gate.output}' is also driven by a gate"
                )
            drivers[gate.output] = gate

        for gate in self.gates:
            for input_signal in gate.inputs:
                if input_signal not in input_set and input_signal not in drivers:
                    raise ValueError(
                        f"Undefined input signal '{input_signal}' used by gate "
                        f"driving '{gate.output}'"
                    )
        for output in output_set:
            if output not in input_set and output not in drivers:
                raise ValueError(f"Undriven primary output '{output}'")

        dependents: dict[Signal, list[Gate]] = defaultdict(list)
        indegree: dict[Gate, int] = {gate: 0 for gate in self.gates}
        for gate in self.gates:
            for input_signal in gate.inputs:
                # Record every consumer, including consumers of primary inputs.
                dependents[input_signal].append(gate)
                if input_signal in drivers:
                    indegree[gate] += 1

        # Preserve source-file order among gates that are simultaneously ready.
        gate_position = {gate: index for index, gate in enumerate(self.gates)}
        ready = deque(
            gate for gate in self.gates if indegree[gate] == 0
        )
        ordered: list[Gate] = []
        while ready:
            gate = ready.popleft()
            ordered.append(gate)
            for dependent in dependents.get(gate.output, []):
                indegree[dependent] -= 1
                if indegree[dependent] == 0:
                    # Stable insertion relative to original gate order.
                    candidates = list(ready)
                    candidates.append(dependent)
                    candidates.sort(key=gate_position.__getitem__)
                    ready = deque(candidates)

        if len(ordered) != len(self.gates):
            cyclic = sorted(
                str(gate.output) for gate, degree in indegree.items() if degree > 0
            )
            raise ValueError(
                "Combinational cycle detected involving gate output(s): "
                + ", ".join(cyclic)
            )

        self._driver_by_signal = drivers
        self._dependents_by_signal = {
            signal: tuple(gates) for signal, gates in dependents.items()
        }
        self._topological_order = tuple(ordered)

    def copy(self) -> "Circuit":
        """Return a structurally independent circuit copy."""
        return Circuit(
            primary_inputs=list(self.primary_inputs),
            primary_outputs=list(self.primary_outputs),
            gates=list(self.gates),
        )

    def replace_gate(self, old_gate: Gate, replacement: Gate) -> None:
        """Replace one gate while preserving its output net, validating atomically."""
        if old_gate not in self.gates:
            raise ValueError("The gate to replace is not part of this circuit")
        if replacement.output != old_gate.output:
            raise ValueError("Replacement gate must drive the original output signal")
        candidate_gates = list(self.gates)
        candidate_gates[candidate_gates.index(old_gate)] = replacement
        candidate = Circuit(
            primary_inputs=list(self.primary_inputs),
            primary_outputs=list(self.primary_outputs),
            gates=candidate_gates,
        )
        self.gates = candidate.gates
        self.validate_and_index()
