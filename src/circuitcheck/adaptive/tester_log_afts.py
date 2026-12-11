
"""Tester-log-driven adaptive test-vector recommendation.

Recommends the next input vector using surviving single-gate hypotheses.
It predicts candidate outputs but never assumes an unmeasured chip response.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from circuitcheck.core import Circuit, Signal
from circuitcheck.diagnosis.hypotheses import FaultHypothesis
from circuitcheck.simulation import (
    CircuitSimulator,
    TestVector,
    generate_random_test_vectors,
    generate_test_vectors,
)
from .selection_strategy import score_partition


@dataclass(frozen=True, slots=True)
class TesterLogAFTSRecommendation:
    """A recommended test and its predicted outcomes, not a measured result."""

    status: str
    reason: str
    recommended_vector: TestVector | None
    predicted_outputs: tuple[
        tuple[str, tuple[tuple[Signal, bool], ...]], ...
    ]
    largest_partition: int
    separated_pairs: int
    candidate_vectors_evaluated: int
    prediction_simulations: int
    candidate_pool_exhaustive: bool


def _vector_key(
    vector: TestVector, input_order: tuple[Signal, ...]
) -> tuple[bool, ...]:
    values = dict(vector.assignments)
    if len(values) != len(input_order) or set(values) != set(input_order):
        raise ValueError(
            "Every test vector must assign each primary input exactly once"
        )
    return tuple(values[signal] for signal in input_order)


def recommend_next_tester_vector(
    reference: Circuit,
    surviving_hypotheses: Iterable[FaultHypothesis],
    previously_tested_vectors: Iterable[TestVector] = (),
    *,
    candidate_vectors: Iterable[TestVector] | None = None,
    max_candidate_vectors: int = 65_536,
    max_prediction_simulations: int = 250_000,
    seed: int = 2026,
) -> TesterLogAFTSRecommendation:
    """Recommend one informative, previously untested input vector.

    Candidate outputs are simulated from the golden circuit with each
    surviving fault hypothesis applied. No actual faulty-device output
    is generated or assumed.
    """
    if not isinstance(reference, Circuit):
        raise TypeError("reference must be a Circuit instance")

    for name, value, minimum in (
        ("max_candidate_vectors", max_candidate_vectors, 1),
        ("max_prediction_simulations", max_prediction_simulations, 0),
    ):
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or value < minimum
        ):
            raise ValueError(f"{name} must be an integer >= {minimum}")

    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    hypotheses = tuple(surviving_hypotheses)
    tested = tuple(previously_tested_vectors)
    input_order = tuple(reference.primary_inputs)
    output_order = tuple(reference.primary_outputs)

    if not hypotheses:
        return TesterLogAFTSRecommendation(
            "NO_VALID_HYPOTHESES",
            "No surviving hypotheses were supplied.",
            None, (), 0, 0, 0, 0, True,
        )

    if len(hypotheses) == 1:
        return TesterLogAFTSRecommendation(
            "UNIQUE",
            "Only one hypothesis remains; no additional test is needed.",
            None, (), 1, 0, 0, 0, True,
        )

    tested_keys = {
        _vector_key(vector, input_order) for vector in tested
    }

    if candidate_vectors is None:
        total = 1 << len(input_order)
        exhaustive = total <= max_candidate_vectors

        if exhaustive:
            pool = generate_test_vectors(
                reference, max_vectors=max_candidate_vectors
            )
        else:
            pool = generate_random_test_vectors(
                reference, max_candidate_vectors, seed=seed
            )
    else:
        pool = tuple(candidate_vectors)
        pool_keys = {
            _vector_key(vector, input_order) for vector in pool
        }
        exhaustive = (
            len(pool) == (1 << len(input_order))
            and len(pool_keys) == len(pool)
        )

    unique_candidates: list[TestVector] = []
    seen: set[tuple[bool, ...]] = set()

    for vector in pool:
        key = _vector_key(vector, input_order)
        if key not in seen and key not in tested_keys:
            seen.add(key)
            unique_candidates.append(vector)

    if not unique_candidates:
        return TesterLogAFTSRecommendation(
            "AMBIGUOUS" if exhaustive else "POOL_EXHAUSTED",
            "No unused candidate vectors remain.",
            None, (), 0, 0, 0, 0, exhaustive,
        )

    model_cache = {
        hypothesis: hypothesis.apply(reference)
        for hypothesis in hypotheses
    }

    best_vector = None
    best_signatures = None
    best_order = None
    prediction_count = 0
    evaluated = 0
    budget_blocked = False

    for index, vector in enumerate(unique_candidates):
        if (
            prediction_count + len(hypotheses)
            > max_prediction_simulations
        ):
            budget_blocked = True
            continue

        signatures = {}

        for hypothesis in hypotheses:
            result = CircuitSimulator.simulate(
                model_cache[hypothesis], vector.as_dict()
            )
            signatures[hypothesis.label] = tuple(
                (signal, result.output_values[signal])
                for signal in output_order
            )
            prediction_count += 1

        score = score_partition(
            signatures, estimated_cost=len(hypotheses)
        )

        order = (
            score.largest_partition,
            -score.separated_pairs,
            score.estimated_cost,
            index,
        )

        evaluated += 1

        if best_order is None or order < best_order:
            best_order = order
            best_vector = vector
            best_signatures = signatures

    # Do not recommend a vector if the entire candidate pool
    # could not be evaluated within the prediction budget.
    if budget_blocked:
        return TesterLogAFTSRecommendation(
            "BUDGET_EXHAUSTED",
            "Prediction budget was insufficient to evaluate every candidate fairly.",
            None, (), 0, 0, evaluated, prediction_count, exhaustive,
        )

    if best_vector is None:
        return TesterLogAFTSRecommendation(
            "BUDGET_EXHAUSTED",
            "No candidate vector could be evaluated.",
            None, (), 0, 0, evaluated, prediction_count, exhaustive,
        )

    best_score = score_partition(best_signatures)

    if best_score.separated_pairs == 0:
        return TesterLogAFTSRecommendation(
            "AMBIGUOUS" if exhaustive else "POOL_EXHAUSTED",
            "No evaluated candidate separates the surviving hypotheses.",
            None, (), best_score.largest_partition, 0,
            evaluated, prediction_count, exhaustive,
        )

    reason = (
        "Selected using minimax partitioning, then separated-pair count, "
        "prediction cost, and deterministic candidate order. "
        "Predicted outputs are not physical measurements."
    )

    return TesterLogAFTSRecommendation(
        "RECOMMENDED",
        reason,
        best_vector,
        tuple(
            (label, signature)
            for label, signature in best_signatures.items()
        ),
        best_score.largest_partition,
        best_score.separated_pairs,
        evaluated,
        prediction_count,
        exhaustive,
    )
