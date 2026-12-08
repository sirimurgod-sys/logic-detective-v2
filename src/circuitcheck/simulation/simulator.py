"""Topological simulation for validated Stage 1 Circuit objects."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from circuitcheck.core import Circuit, Signal

from .logic import evaluate_gate


class SimulationError(ValueError):
    """Raised when a circuit cannot be simulated with the supplied inputs."""


@dataclass(frozen=True, slots=True)
class SimulationResult:
    """Immutable snapshot of all net values from one circuit simulation."""

    signal_values: Mapping[Signal, bool]
    output_values: Mapping[Signal, bool]

    def get_value(self, signal: Signal | str) -> bool:
        key = Signal(signal) if isinstance(signal, str) else signal
        try:
            return self.signal_values[key]
        except KeyError as exc:
            raise KeyError(f"No simulated value exists for signal '{key}'") from exc


class CircuitSimulator:
    """Evaluate a Stage 1 circuit using its validated topological gate order."""

    @staticmethod
    def simulate(
        circuit: Circuit, input_values: Mapping[Signal | str, bool]
    ) -> SimulationResult:
        if not isinstance(circuit, Circuit):
            raise TypeError("circuit must be a Circuit instance")
        if not isinstance(input_values, Mapping):
            raise TypeError("input_values must be a mapping of signals to booleans")

        normalized: dict[Signal, bool] = {}
        for raw_signal, value in input_values.items():
            if isinstance(raw_signal, str):
                signal = Signal(raw_signal)
            elif isinstance(raw_signal, Signal):
                signal = raw_signal
            else:
                raise SimulationError("Input keys must be Signal instances or strings")
            if signal in normalized:
                raise SimulationError(f"Duplicate input assignment for '{signal}'")
            if type(value) is not bool:
                raise SimulationError(f"Input value for '{signal}' must be a boolean")
            normalized[signal] = value

        expected = set(circuit.primary_inputs)
        supplied = set(normalized)
        missing = expected - supplied
        extra = supplied - expected
        if missing or extra:
            details: list[str] = []
            if missing:
                details.append("missing: " + ", ".join(sorted(s.name for s in missing)))
            if extra:
                details.append("unexpected: " + ", ".join(sorted(s.name for s in extra)))
            raise SimulationError("Primary-input assignment mismatch (" + "; ".join(details) + ")")

        values = dict(normalized)
        for gate in circuit.topological_order:
            try:
                gate_inputs = [values[signal] for signal in gate.inputs]
            except KeyError as exc:  # Defensive: validated circuits should not reach this.
                raise SimulationError(
                    f"No value available for input '{exc.args[0]}' of gate '{gate.output}'"
                ) from exc
            values[gate.output] = evaluate_gate(gate, gate_inputs)

        output_values = {signal: values[signal] for signal in circuit.primary_outputs}
        return SimulationResult(
            signal_values=MappingProxyType(values),
            output_values=MappingProxyType(output_values),
        )
