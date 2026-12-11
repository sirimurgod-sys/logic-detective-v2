
"""Fault-aware simulation for logical stuck-at faults (SA0 and SA1).

The original CircuitSimulator remains unchanged. Faults are applied to
logical nets during evaluation so every downstream gate sees the faulty value.
"""
from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from circuitcheck.core import Circuit, Signal
from .logic import evaluate_gate
from .simulator import SimulationError, SimulationResult

if TYPE_CHECKING:
    from circuitcheck.innovation.fault_models import FaultDescriptor


@dataclass(frozen=True, slots=True)
class FaultAwareCircuitSimulator:
    """Simulate a circuit while injecting one or more stuck-at net faults."""

    @staticmethod
    def simulate(
        circuit: Circuit,
        input_values: Mapping[Signal | str, bool],
        faults: Iterable[FaultDescriptor],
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
                raise SimulationError(
                    "Input keys must be Signal instances or strings"
                )

            if signal in normalized:
                raise SimulationError(
                    f"Duplicate input assignment for '{signal}'"
                )
            if type(value) is not bool:
                raise SimulationError(
                    f"Input value for '{signal}' must be a boolean"
                )
            normalized[signal] = value

        expected = set(circuit.primary_inputs)
        supplied = set(normalized)
        missing = expected - supplied
        extra = supplied - expected

        if missing or extra:
            details: list[str] = []
            if missing:
                details.append(
                    "missing: " + ", ".join(sorted(s.name for s in missing))
                )
            if extra:
                details.append(
                    "unexpected: " + ", ".join(sorted(s.name for s in extra))
                )
            raise SimulationError(
                "Primary-input assignment mismatch ("
                + "; ".join(details)
                + ")"
            )

        # Validate and normalize the requested logical net faults.
        valid_sites = set(circuit.primary_inputs)
        valid_sites.update(gate.output for gate in circuit.gates)

        forced_values: dict[Signal, bool] = {}

        try:
            fault_list = tuple(faults)
        except TypeError as exc:
            raise SimulationError("faults must be an iterable of fault descriptors") from exc

        for fault in fault_list:
            try:
                site_name = fault.site
                mode = fault.mode
                fault_value = fault.value
            except AttributeError as exc:
                raise SimulationError(
                    "Each fault must provide site, mode, and value"
                ) from exc

            if not isinstance(site_name, str) or not site_name.strip():
                raise SimulationError("Fault site must be a non-empty signal name")
            if mode != "stuck_at":
                raise SimulationError("Only 'stuck_at' faults are supported")
            if type(fault_value) is not int or fault_value not in (0, 1):
                raise SimulationError("Stuck-at value must be integer 0 or 1")

            try:
                site = Signal(site_name)
            except ValueError as exc:
                raise SimulationError(str(exc)) from exc

            if site not in valid_sites:
                raise SimulationError(
                    f"Fault site '{site}' does not exist in the circuit"
                )
            if site in forced_values:
                raise SimulationError(
                    f"Multiple faults target the same signal '{site}'"
                )

            forced_values[site] = bool(fault_value)

        # Apply faults to primary inputs before any gate is evaluated.
        values = dict(normalized)
        for site, forced_value in forced_values.items():
            if site in values:
                values[site] = forced_value

        # Evaluate gates normally, overriding a faulty net immediately
        # after its driving gate. Downstream gates then see the forced value.
        for gate in circuit.topological_order:
            try:
                gate_inputs = [values[signal] for signal in gate.inputs]
            except KeyError as exc:
                raise SimulationError(
                    f"No value available for input '{exc.args[0]}' "
                    f"of gate '{gate.output}'"
                ) from exc

            result = evaluate_gate(gate, gate_inputs)
            values[gate.output] = forced_values.get(gate.output, result)

        output_values = {
            signal: values[signal] for signal in circuit.primary_outputs
        }

        return SimulationResult(
            signal_values=MappingProxyType(values),
            output_values=MappingProxyType(output_values),
        )
