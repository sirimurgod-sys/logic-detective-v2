"""Diagnosis of simultaneous stuck-at faults on pins of one selected gate."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from circuitcheck.core import Circuit, Signal
from circuitcheck.innovation.gate_pin_faults import (
    GatePinFaultHypothesis,
    generate_gate_pin_fault_hypotheses,
    simulate_gate_pin_faults,
)
from circuitcheck.innovation.tester_log import TesterObservation
from circuitcheck.simulation import TestVector


@dataclass(frozen=True, slots=True)
class GatePinFaultAssessment:
    hypothesis: GatePinFaultHypothesis
    consistent: bool
    supporting_observations: int
    contradicted_observations: int


@dataclass(frozen=True, slots=True)
class SingleGateMultiFaultDiagnosis:
    gate_output: str
    hypotheses: tuple[GatePinFaultHypothesis, ...]
    assessments: tuple[GatePinFaultAssessment, ...]
    observation_count: int
    prediction_simulations: int

    @property
    def remaining_hypotheses(self) -> tuple[GatePinFaultHypothesis, ...]:
        return tuple(a.hypothesis for a in self.assessments if a.consistent)

    @property
    def status(self) -> str:
        count = len(self.remaining_hypotheses)
        if count == 0:
            return "NO_MATCHING_HYPOTHESIS"
        if count == 1:
            return "UNIQUE_WITHIN_MODEL"
        return "AMBIGUOUS"


def _validate_observation(circuit: Circuit, observation: TesterObservation):
    if not isinstance(observation.test_id, str) or not observation.test_id.strip():
        raise ValueError("Each tester observation must have a non-empty test_id")
    expected_inputs = {s.name for s in circuit.primary_inputs}
    expected_outputs = {s.name for s in circuit.primary_outputs}
    supplied_inputs = set(observation.vector)
    supplied_outputs = set(observation.outputs)
    if supplied_inputs != expected_inputs:
        raise ValueError(
            f"Test {observation.test_id}: input mismatch; "
            f"missing={sorted(expected_inputs - supplied_inputs)}, "
            f"extra={sorted(supplied_inputs - expected_inputs)}"
        )
    if supplied_outputs != expected_outputs:
        raise ValueError(
            f"Test {observation.test_id}: output mismatch; "
            f"missing={sorted(expected_outputs - supplied_outputs)}, "
            f"extra={sorted(supplied_outputs - expected_outputs)}"
        )
    for field_name, mapping in (("input", observation.vector), ("output", observation.outputs)):
        for name, value in mapping.items():
            if type(value) not in (int, bool) or value not in (0, 1):
                raise ValueError(
                    f"Test {observation.test_id}: {field_name} bit {name!r} must be 0 or 1"
                )
    vector = TestVector.from_mapping({
        signal: bool(observation.vector[signal.name])
        for signal in circuit.primary_inputs
    })
    actual = {Signal(name): bool(value) for name, value in observation.outputs.items()}
    return vector, actual


def diagnose_single_gate_multi_fault(
    reference: Circuit,
    observations: Iterable[TesterObservation],
    gate_output: str,
    *,
    max_simultaneous_faults: int = 2,
    max_hypotheses: int = 10_000,
) -> SingleGateMultiFaultDiagnosis:
    """Filter bounded same-gate pin-fault hypotheses against measured outputs.

    This function does not infer physical certainty. It reports consistency
    only within the selected gate, stuck-at-pin model and supplied observations.
    """
    if not isinstance(reference, Circuit):
        raise TypeError("reference must be a Circuit instance")
    records = tuple(observations)
    if not records:
        raise ValueError("At least one tester observation is required")

    vectors_and_outputs = tuple(_validate_observation(reference, item) for item in records)
    hypotheses = generate_gate_pin_fault_hypotheses(
        reference,
        gate_output,
        max_simultaneous_faults=max_simultaneous_faults,
        max_hypotheses=max_hypotheses,
    )

    assessments = []
    prediction_count = 0
    for hypothesis in hypotheses:
        support = 0
        contradicted = 0
        for vector, actual in vectors_and_outputs:
            predicted = simulate_gate_pin_faults(
                reference, vector.as_dict(), hypothesis.faults
            ).output_values
            prediction_count += 1
            if all(predicted[signal] == actual[signal] for signal in reference.primary_outputs):
                support += 1
            else:
                contradicted += 1
        assessments.append(GatePinFaultAssessment(
            hypothesis=hypothesis,
            consistent=(contradicted == 0),
            supporting_observations=support,
            contradicted_observations=contradicted,
        ))

    return SingleGateMultiFaultDiagnosis(
        gate_output=str(gate_output),
        hypotheses=hypotheses,
        assessments=tuple(assessments),
        observation_count=len(records),
        prediction_simulations=prediction_count,
    )
