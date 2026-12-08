"""Structural backward tracing through a validated combinational circuit."""

from __future__ import annotations

from dataclasses import dataclass

from circuitcheck.core import Circuit, Gate, Signal


class BacktraceError(ValueError):
    """Raised when a requested signal cannot be traced in the circuit."""


@dataclass(frozen=True, slots=True)
class BacktraceStep:
    """One signal encountered while traversing from an output toward inputs.

    ``parent_signal`` is the output signal of the gate whose input led to this
    step. It is ``None`` for the initial target signal.
    """

    signal: Signal
    driver_gate: Gate | None
    depth: int
    parent_signal: Signal | None

    @property
    def is_primary_input(self) -> bool:
        return self.driver_gate is None


@dataclass(frozen=True, slots=True)
class BacktraceResult:
    """Deterministic structural fan-in trace for one target signal."""

    target: Signal
    steps: tuple[BacktraceStep, ...]
    gates: tuple[Gate, ...]
    primary_inputs: tuple[Signal, ...]

    @property
    def signals(self) -> tuple[Signal, ...]:
        """Signals in first-visit, depth-first traversal order."""
        return tuple(step.signal for step in self.steps)


class Backtracer:
    """Trace a declared output or any known signal toward primary inputs.

    The traversal follows each gate's declared input order. Shared fan-in
    signals and gates are visited once, preventing duplicate work in diamond
    shaped circuits. The result is a structural cone, not a fault diagnosis.
    """

    def __init__(self, circuit: Circuit) -> None:
        if not isinstance(circuit, Circuit):
            raise TypeError("circuit must be a Circuit instance")
        self._circuit = circuit
        self._primary_inputs = set(circuit.primary_inputs)
        self._known_signals = (
            self._primary_inputs
            | set(circuit.primary_outputs)
            | set(circuit.driver_by_signal)
        )
        for gate in circuit.gates:
            self._known_signals.update(gate.inputs)

    def trace_output(self, output: Signal | str) -> BacktraceResult:
        """Trace backward from a declared primary output."""
        target = self._coerce_signal(output)
        if target not in self._circuit.primary_outputs:
            raise BacktraceError(f"Signal '{target}' is not a declared primary output")
        return self.trace_signal(target)

    def trace_signal(self, signal: Signal | str) -> BacktraceResult:
        """Trace the transitive fan-in cone of a known signal."""
        target = self._coerce_signal(signal)
        if target not in self._known_signals:
            raise BacktraceError(f"Unknown signal '{target}' in circuit")

        steps: list[BacktraceStep] = []
        gates: list[Gate] = []
        primary_inputs: list[Signal] = []
        visited_signals: set[Signal] = set()
        visited_gates: set[Gate] = set()

        def visit(current: Signal, depth: int, parent: Signal | None) -> None:
            if current in visited_signals:
                return
            visited_signals.add(current)
            driver = self._circuit.get_driver(current)
            steps.append(BacktraceStep(current, driver, depth, parent))

            if driver is None:
                if current in self._primary_inputs:
                    primary_inputs.append(current)
                return

            if driver not in visited_gates:
                visited_gates.add(driver)
                gates.append(driver)
            for input_signal in driver.inputs:
                visit(input_signal, depth + 1, current)

        visit(target, 0, None)
        return BacktraceResult(
            target=target,
            steps=tuple(steps),
            gates=tuple(gates),
            primary_inputs=tuple(primary_inputs),
        )

    @staticmethod
    def _coerce_signal(signal: Signal | str) -> Signal:
        if isinstance(signal, Signal):
            return signal
        if isinstance(signal, str):
            try:
                return Signal(signal)
            except ValueError as exc:
                raise BacktraceError(str(exc)) from exc
        raise TypeError("signal must be a Signal or string")
