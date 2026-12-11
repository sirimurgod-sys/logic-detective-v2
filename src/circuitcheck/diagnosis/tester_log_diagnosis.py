
"""Tester-log-driven comparison and adaptive diagnosis."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from circuitcheck.core import Circuit, Signal
from circuitcheck.diagnosis.cpt import CPTResult, run_cpt
from circuitcheck.diagnosis.hypotheses import (
    FaultHypothesis,
    generate_gate_substitution_hypotheses,
)
from circuitcheck.diagnosis.ranking import GateRanking, rank_gates
from circuitcheck.innovation.tester_log import (
    TesterObservation,
    load_tester_csv,
)
from circuitcheck.simulation import (
    CircuitSimulator,
    CircuitComparisonResult,
    TestCaseComparison,
    TestVector,
)

if TYPE_CHECKING:
    from circuitcheck.adaptive.tester_log_afts import (
        TesterLogAFTSRecommendation,
    )


def _make_test_vector(
    circuit: Circuit,
    observation: TesterObservation,
) -> TestVector:
    """Convert tester input bits into a project TestVector."""
    expected_inputs = {signal.name for signal in circuit.primary_inputs}
    supplied_inputs = set(observation.vector)

    if supplied_inputs != expected_inputs:
        missing = sorted(expected_inputs - supplied_inputs)
        extra = sorted(supplied_inputs - expected_inputs)
        raise ValueError(
            f"Test {observation.test_id}: input signal mismatch; "
            f"missing={missing}, extra={extra}"
        )

    assignments = {
        signal: bool(observation.vector[signal.name])
        for signal in circuit.primary_inputs
    }
    return TestVector.from_mapping(assignments)


def compare_tester_observations(
    reference: Circuit,
    observations: Iterable[TesterObservation],
) -> CircuitComparisonResult:
    """Compare golden simulation outputs with measured tester outputs."""
    if not isinstance(reference, Circuit):
        raise TypeError("reference must be a Circuit instance")

    observation_list = tuple(observations)
    if not observation_list:
        raise ValueError("At least one tester observation is required")

    expected_outputs = {signal.name for signal in reference.primary_outputs}
    cases = []

    for observation in observation_list:
        vector = _make_test_vector(reference, observation)

        supplied_outputs = set(observation.outputs)
        if supplied_outputs != expected_outputs:
            missing = sorted(expected_outputs - supplied_outputs)
            extra = sorted(supplied_outputs - expected_outputs)
            raise ValueError(
                f"Test {observation.test_id}: output signal mismatch; "
                f"missing={missing}, extra={extra}"
            )

        simulated = CircuitSimulator.simulate(
            reference, vector.as_dict()
        ).output_values

        actual = {
            Signal(name): bool(value)
            for name, value in observation.outputs.items()
        }

        expected = {
            signal: simulated[signal]
            for signal in reference.primary_outputs
        }

        mismatches = tuple(
            signal
            for signal in reference.primary_outputs
            if expected[signal] != actual[signal]
        )

        cases.append(
            TestCaseComparison(
                vector=vector,
                expected_outputs=expected,
                actual_outputs=actual,
                mismatching_outputs=mismatches,
            )
        )

    return CircuitComparisonResult(tuple(cases))


def compare_tester_csv(
    reference: Circuit,
    csv_path: str | Path,
) -> CircuitComparisonResult:
    """Load a tester CSV and compare its observations against the reference."""
    observations = load_tester_csv(csv_path)
    return compare_tester_observations(reference, observations)


@dataclass(frozen=True, slots=True)
class TesterLogDiagnosisResult:
    """Combined tester-log diagnosis and adaptive recommendation."""

    comparison: CircuitComparisonResult
    cpt: CPTResult
    rankings: tuple[GateRanking, ...]
    hypotheses: tuple[FaultHypothesis, ...]
    remaining_hypotheses: tuple[FaultHypothesis, ...]
    next_test_recommendation: TesterLogAFTSRecommendation


def diagnose_tester_log(
    reference: Circuit,
    observations: Iterable[TesterObservation],
    *,
    candidate_vectors: Iterable[TestVector] | None = None,
    max_candidate_vectors: int = 65_536,
    max_prediction_simulations: int = 250_000,
    seed: int = 2026,
) -> TesterLogDiagnosisResult:
    """Diagnose tester observations and recommend the next informative test.

    Actual tester measurements are used to filter hypotheses.
    AFTS predictions are kept separate from physical measurements.
    """
    # Local import avoids introducing an eager dependency between
    # the diagnosis and adaptive package initialization.
    from circuitcheck.adaptive.tester_log_afts import (
        recommend_next_tester_vector,
    )

    comparison = compare_tester_observations(reference, observations)

    if comparison.failed_count == 0:
        cpt = CPTResult((), (), ())
        rankings = ()
        hypotheses = ()
        survivors = ()
    else:
        cpt = run_cpt(reference, comparison)
        rankings = rank_gates(reference, cpt.suspect_gates)

        hypotheses = generate_gate_substitution_hypotheses(
            reference, cpt.suspect_gates
        )

        survivors_list = []

        for hypothesis in hypotheses:
            candidate = hypothesis.apply(reference)
            consistent = True

            for case in comparison.cases:
                predicted = CircuitSimulator.simulate(
                    candidate, case.vector.as_dict()
                ).output_values

                if any(
                    predicted[signal] != case.actual_outputs[signal]
                    for signal in reference.primary_outputs
                ):
                    consistent = False
                    break

            if consistent:
                survivors_list.append(hypothesis)

        survivors = tuple(survivors_list)

    # Every vector already present in the tester log is excluded
    # from the next-test candidate pool.
    previously_tested = tuple(
        case.vector for case in comparison.cases
    )

    recommendation = recommend_next_tester_vector(
        reference,
        survivors,
        previously_tested_vectors=previously_tested,
        candidate_vectors=candidate_vectors,
        max_candidate_vectors=max_candidate_vectors,
        max_prediction_simulations=max_prediction_simulations,
        seed=seed,
    )

    return TesterLogDiagnosisResult(
        comparison=comparison,
        cpt=cpt,
        rankings=rankings,
        hypotheses=hypotheses,
        remaining_hypotheses=survivors,
        next_test_recommendation=recommendation,
    )
