
"""Single stuck-at fault diagnosis using fault-aware simulation."""

from dataclasses import dataclass
from collections.abc import Iterable

from circuitcheck.core import Circuit
from circuitcheck.simulation import (
    CircuitSimulator,
    FaultAwareCircuitSimulator,
    TestVector,
)
from circuitcheck.innovation.fault_models import (
    FaultHypothesis as StuckAtFaultHypothesis,
    generate_stuck_at_hypotheses,
)


@dataclass(frozen=True, slots=True)
class StuckAtHypothesisAssessment:
    """Evaluation of one stuck-at fault hypothesis."""

    hypothesis: StuckAtFaultHypothesis
    consistent_with_observations: bool
    supporting_vectors: int
    contradicted_vectors: int


@dataclass(frozen=True, slots=True)
class StuckAtDiagnosisResult:
    """Result of single stuck-at fault diagnosis."""

    hypotheses: tuple[StuckAtFaultHypothesis, ...]
    assessments: tuple[StuckAtHypothesisAssessment, ...]
    tested_vectors: int

    @property
    def remaining_hypotheses(self) -> tuple[StuckAtFaultHypothesis, ...]:
        return tuple(
            assessment.hypothesis
            for assessment in self.assessments
            if assessment.consistent_with_observations
        )


def diagnose_stuck_at(
    reference: Circuit,
    faulty: Circuit,
    vectors: Iterable[TestVector],
    *,
    max_hypotheses: int = 10_000,
) -> StuckAtDiagnosisResult:
    """Identify single SA0/SA1 faults consistent with observed outputs."""

    vector_list = tuple(vectors)

    if not vector_list:
        raise ValueError("At least one test vector is required")

    if max_hypotheses < 1:
        raise ValueError("max_hypotheses must be >= 1")

    reference_inputs = tuple(str(signal) for signal in reference.primary_inputs)
    faulty_inputs = tuple(str(signal) for signal in faulty.primary_inputs)
    reference_outputs = tuple(str(signal) for signal in reference.primary_outputs)
    faulty_outputs = tuple(str(signal) for signal in faulty.primary_outputs)

    if reference_inputs != faulty_inputs:
        raise ValueError("Reference and faulty circuits must have matching inputs")

    if reference_outputs != faulty_outputs:
        raise ValueError("Reference and faulty circuits must have matching outputs")

    # Candidate fault locations: primary inputs and internal gate outputs.
    candidate_sites = [
        str(signal) for signal in reference.primary_inputs
    ] + [
        str(gate.output) for gate in reference.gates
    ]

    hypotheses = generate_stuck_at_hypotheses(
        candidate_sites,
        max_simultaneous_faults=1,
        max_hypotheses=max_hypotheses,
    )

    # Record the actual faulty-circuit outputs for every test vector.
    observations = [
        (
            vector,
            dict(
                CircuitSimulator.simulate(
                    faulty, vector.as_dict()
                ).output_values
            ),
        )
        for vector in vector_list
    ]

    assessments = []

    # Compare every candidate fault against the observed outputs.
    for hypothesis in hypotheses:
        supporting = 0
        contradicted = 0

        for vector, actual_outputs in observations:
            predicted_outputs = dict(
                FaultAwareCircuitSimulator.simulate(
                    reference,
                    vector.as_dict(),
                    hypothesis.faults,
                ).output_values
            )

            if predicted_outputs == actual_outputs:
                supporting += 1
            else:
                contradicted += 1

        assessments.append(
            StuckAtHypothesisAssessment(
                hypothesis=hypothesis,
                consistent_with_observations=(contradicted == 0),
                supporting_vectors=supporting,
                contradicted_vectors=contradicted,
            )
        )

    return StuckAtDiagnosisResult(
        hypotheses=hypotheses,
        assessments=tuple(assessments),
        tested_vectors=len(vector_list),
    )
