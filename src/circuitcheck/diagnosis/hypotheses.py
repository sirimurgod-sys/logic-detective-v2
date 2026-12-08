"""Gate-substitution fault hypotheses and circuit prediction helpers."""
from dataclasses import dataclass
from itertools import product
from types import MappingProxyType
from typing import Mapping, Iterable

from circuitcheck.core import Circuit, Gate, GateType, Signal
from circuitcheck.simulation import CircuitSimulator, TestVector


@dataclass(frozen=True, slots=True)
class FaultHypothesis:
    """One single-gate substitution hypothesis against a golden circuit."""
    gate_output: Signal
    original_type: GateType
    replacement_type: GateType

    @property
    def label(self) -> str:
        return f"{self.gate_output}: {self.original_type.value}->{self.replacement_type.value}"

    def apply(self, circuit: Circuit) -> Circuit:
        original = circuit.get_driver(self.gate_output)
        if original is None or original.gate_type is not self.original_type:
            raise ValueError(f"Hypothesis does not match circuit at {self.gate_output}")
        replacement = Gate(self.replacement_type, original.output, original.inputs)
        candidate = circuit.copy()
        candidate.replace_gate(original, replacement)
        return candidate


def generate_gate_substitution_hypotheses(
    circuit: Circuit, suspect_gates: Iterable[Gate | Signal | str],
) -> tuple[FaultHypothesis, ...]:
    """Enumerate supported, arity-compatible single-gate substitutions."""
    hypotheses: list[FaultHypothesis] = []
    seen: set[tuple[Signal, GateType]] = set()
    for suspect in suspect_gates:
        if isinstance(suspect, Gate):
            gate = circuit.get_driver(suspect.output)
            if gate != suspect:
                raise ValueError(f"Gate {suspect.output} is not in the supplied circuit")
        else:
            signal = Signal(suspect) if isinstance(suspect, str) else suspect
            if not isinstance(signal, Signal):
                raise TypeError("suspects must be Gate, Signal, or signal-name values")
            gate = circuit.get_driver(signal)
            if gate is None:
                raise ValueError(f"No gate drives suspect signal {signal}")
        allowed = (GateType.NOT, GateType.BUF, GateType.BUFF) if gate.gate_type.is_unary else tuple(
            kind for kind in GateType if not kind.is_unary
        )
        for replacement in allowed:
            key = (gate.output, replacement)
            if replacement is gate.gate_type or key in seen:
                continue
            seen.add(key)
            hypotheses.append(FaultHypothesis(gate.output, gate.gate_type, replacement))
    return tuple(hypotheses)


def predict_hypothesis_outputs(
    reference: Circuit, hypothesis: FaultHypothesis, vector: TestVector,
) -> Mapping[Signal, bool]:
    candidate = hypothesis.apply(reference)
    return MappingProxyType(dict(CircuitSimulator.simulate(candidate, vector.as_dict()).output_values))
