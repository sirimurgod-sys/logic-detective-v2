"""AFTS recommendation for surviving single-gate pin multi-fault hypotheses."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from circuitcheck.core import Circuit
from circuitcheck.innovation.gate_pin_faults import (
    GatePinFaultHypothesis,
    simulate_gate_pin_faults,
)
from circuitcheck.simulation import (
    TestVector,
    generate_random_test_vectors,
    generate_test_vectors,
)
from .selection_strategy import score_partition


@dataclass(frozen=True, slots=True)
class GatePinAFTSRecommendation:
    status: str
    reason: str
    recommended_vector: TestVector | None
    predicted_outputs: tuple[tuple[str, tuple[tuple[str, bool], ...]], ...]
    largest_partition: int
    separated_pairs: int
    candidate_vectors_evaluated: int
    prediction_simulations: int
    candidate_pool_exhaustive: bool


def _key(vector: TestVector, input_order):
    assignments = vector.as_dict()
    if set(assignments) != set(input_order) or len(assignments) != len(input_order):
        raise ValueError("Each candidate vector must assign every primary input exactly once")
    return tuple(bool(assignments[s]) for s in input_order)


def recommend_next_gate_pin_fault_test(
    reference: Circuit,
    surviving_hypotheses: Iterable[GatePinFaultHypothesis],
    previously_tested_vectors: Iterable[TestVector] = (),
    *,
    candidate_vectors: Iterable[TestVector] | None = None,
    max_candidate_vectors: int = 65_536,
    max_prediction_simulations: int = 250_000,
    seed: int = 2026,
) -> GatePinAFTSRecommendation:
    """Choose an unused vector by minimax partitioning of candidate outputs."""
    if not isinstance(reference, Circuit):
        raise TypeError("reference must be a Circuit instance")
    for name, value, minimum in (
        ("max_candidate_vectors", max_candidate_vectors, 1),
        ("max_prediction_simulations", max_prediction_simulations, 0),
    ):
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")

    hypotheses = tuple(surviving_hypotheses)
    if not hypotheses:
        return GatePinAFTSRecommendation(
            "NO_VALID_HYPOTHESES", "No surviving hypotheses were supplied.",
            None, (), 0, 0, 0, 0, True
        )
    if len(hypotheses) == 1:
        return GatePinAFTSRecommendation(
            "UNIQUE", "Only one hypothesis remains within the supported model.",
            None, (), 1, 0, 0, 0, True
        )

    input_order = tuple(reference.primary_inputs)
    tested_keys = {_key(v, input_order) for v in previously_tested_vectors}

    if candidate_vectors is None:
        total = 1 << len(input_order)
        exhaustive = total <= max_candidate_vectors
        if exhaustive:
            pool = tuple(generate_test_vectors(reference, max_vectors=max_candidate_vectors))
        else:
            pool = tuple(generate_random_test_vectors(reference, max_candidate_vectors, seed=seed))
    else:
        pool = tuple(candidate_vectors)
        keys = [_key(v, input_order) for v in pool]
        exhaustive = len(keys) == (1 << len(input_order)) and len(set(keys)) == len(keys)

    unique = []
    seen = set()
    for vector in pool:
        key = _key(vector, input_order)
        if key not in seen and key not in tested_keys:
            seen.add(key)
            unique.append(vector)
    if not unique:
        return GatePinAFTSRecommendation(
            "AMBIGUOUS" if exhaustive else "POOL_EXHAUSTED",
            "No unused candidate vectors remain.",
            None, (), 0, 0, 0, 0, exhaustive
        )

    best = None
    best_signatures = None
    best_order = None
    evaluated = 0
    simulations = 0
    budget_blocked = False

    for index, vector in enumerate(unique):
        required = len(hypotheses)
        if simulations + required > max_prediction_simulations:
            budget_blocked = True
            continue
        signatures = {}
        for hypothesis in hypotheses:
            result = simulate_gate_pin_faults(
                reference, vector.as_dict(), hypothesis.faults
            )
            signatures[hypothesis.label] = tuple(
                (signal.name, bool(result.output_values[signal]))
                for signal in reference.primary_outputs
            )
            simulations += 1
        score = score_partition(signatures, estimated_cost=required)
        order = (score.largest_partition, -score.separated_pairs, score.estimated_cost, index)
        evaluated += 1
        if best_order is None or order < best_order:
            best_order, best, best_signatures = order, vector, signatures

    # Fairness: do not recommend from a partially searched candidate pool.
    if budget_blocked:
        return GatePinAFTSRecommendation(
            "BUDGET_EXHAUSTED",
            "Prediction budget could not evaluate the complete candidate pool fairly.",
            None, (), 0, 0, evaluated, simulations, exhaustive
        )
    if best is None:
        return GatePinAFTSRecommendation(
            "BUDGET_EXHAUSTED", "No candidate vector could be evaluated.",
            None, (), 0, 0, evaluated, simulations, exhaustive
        )

    score = score_partition(best_signatures)
    if score.separated_pairs == 0:
        return GatePinAFTSRecommendation(
            "AMBIGUOUS" if exhaustive else "POOL_EXHAUSTED",
            "No evaluated vector separates the surviving hypotheses.",
            None, (), score.largest_partition, 0, evaluated, simulations, exhaustive
        )

    return GatePinAFTSRecommendation(
        "RECOMMENDED",
        "Minimax partitioning selected this vector. Predicted outputs are model "
        "simulations, not physical tester measurements.",
        best,
        tuple((label, signature) for label, signature in best_signatures.items()),
        score.largest_partition,
        score.separated_pairs,
        evaluated,
        simulations,
        exhaustive,
    )
