"""Adaptive Fault-Driven Test Selection for supported single-gate hypotheses."""
from __future__ import annotations
from collections.abc import Callable, Iterable
import time

from circuitcheck.core import Circuit, Signal
from circuitcheck.diagnosis.hypotheses import FaultHypothesis
from circuitcheck.simulation import (CircuitSimulator, TestVector,
    generate_random_test_vectors, generate_test_vectors)
from .models import (AdaptiveEvent, AdaptiveIteration, AdaptiveResult, AdaptiveStatus)
from .selection_strategy import score_partition


def _key(vector: TestVector, input_order: tuple[Signal, ...]) -> tuple[bool, ...]:
    values = dict(vector.assignments)
    if set(values) != set(input_order) or len(values) != len(input_order):
        raise ValueError("Every AFTS vector must assign each primary input exactly once")
    return tuple(values[signal] for signal in input_order)


def run_afts(
    reference: Circuit,
    faulty: Circuit,
    hypotheses: Iterable[FaultHypothesis],
    initial_vectors: Iterable[TestVector],
    *,
    candidate_vectors: Iterable[TestVector] | None = None,
    max_candidate_vectors: int = 65_536,
    max_tests: int = 16,
    max_prediction_simulations: int = 250_000,
    seed: int = 2026,
    on_event: Callable[[AdaptiveEvent], None] | None = None,
) -> AdaptiveResult:
    """Filter on original evidence, then adaptively select one vector per iteration.

    The full binary input space is used when it fits the configured pool bound;
    otherwise a deterministic unique random sample is used and marked non-exhaustive.
    Prediction simulations and executions against the observed faulty circuit are
    counted separately. No probability distribution over hypotheses is assumed.
    """
    for name, value, minimum in (("max_candidate_vectors", max_candidate_vectors, 1),
                                 ("max_tests", max_tests, 0),
                                 ("max_prediction_simulations", max_prediction_simulations, 0)):
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            raise ValueError(f"{name} must be an integer >= {minimum}")
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("seed must be an integer")
    start = time.perf_counter()
    if not isinstance(reference, Circuit) or not isinstance(faulty, Circuit):
        raise TypeError("reference and faulty must be Circuit instances")
    if set(reference.primary_inputs) != set(faulty.primary_inputs):
        raise ValueError("Reference and faulty circuits must have identical primary inputs")
    if set(reference.primary_outputs) != set(faulty.primary_outputs):
        raise ValueError("Reference and faulty circuits must have identical primary outputs")
    hs = tuple(hypotheses)
    initial = tuple(initial_vectors)
    input_order = tuple(reference.primary_inputs)
    output_order = tuple(reference.primary_outputs)
    initial_keys = {_key(v, input_order) for v in initial}
    # Crucial ordering: original Stage 2 evidence eliminates hypotheses first.
    initial_observations = {}
    for vector in initial:
        actual_map = CircuitSimulator.simulate(faulty, vector.as_dict()).output_values
        initial_observations[_key(vector, input_order)] = tuple(
            (signal, actual_map[signal]) for signal in output_order)
    prediction_cache: dict[tuple[FaultHypothesis, tuple[bool, ...]], tuple[tuple[Signal, bool], ...]] = {}
    model_cache = {h: h.apply(reference) for h in hs}
    survivors = []
    for hypothesis in hs:
        consistent = True
        for vector in initial:
            predicted = CircuitSimulator.simulate(model_cache[hypothesis], vector.as_dict()).output_values
            if tuple(predicted.items()) != initial_observations[_key(vector, input_order)]:
                consistent = False
                break
        if consistent:
            survivors.append(hypothesis)
    survivors = tuple(survivors)
    eliminated_initial = tuple(h for h in hs if h not in survivors)

    def emit(event: AdaptiveEvent) -> None:
        if on_event is not None:
            on_event(event)

    emit(AdaptiveEvent("initial_filter", f"Original evidence retained {len(survivors)} of {len(hs)} hypotheses.",
                       remaining=tuple(h.label for h in survivors),
                       eliminated=tuple(h.label for h in eliminated_initial)))
    if not survivors:
        return AdaptiveResult(AdaptiveStatus.NO_VALID_HYPOTHESES,
            "No generated single-gate hypothesis matches all original Stage 2 observations.",
            hs, survivors, (), survivors, eliminated_initial, 0, True, 0, 0,
            time.perf_counter() - start)
    if len(survivors) == 1:
        return AdaptiveResult(AdaptiveStatus.UNIQUE,
            "Original Stage 2 evidence already leaves one hypothesis; no adaptive test was needed.",
            hs, survivors, (), survivors, eliminated_initial, 0, True, 0, 0,
            time.perf_counter() - start)

    if candidate_vectors is None:
        total = 1 << len(input_order)
        exhaustive = total <= max_candidate_vectors
        if exhaustive:
            pool = generate_test_vectors(reference, max_vectors=max_candidate_vectors)
        else:
            pool = generate_random_test_vectors(reference, max_candidate_vectors, seed=seed)
    else:
        pool = tuple(candidate_vectors)
        # A caller-supplied pool is explicitly treated as sampled unless it covers
        # every possible input assignment exactly once.
        exhaustive = len(pool) == (1 << len(input_order)) and len({_key(v, input_order) for v in pool}) == len(pool)
    unique_pool: list[TestVector] = []
    seen_pool: set[tuple[bool, ...]] = set()
    for vector in pool:
        key = _key(vector, input_order)
        if key not in seen_pool and key not in initial_keys:
            seen_pool.add(key)
            unique_pool.append(vector)
    pool = tuple(unique_pool)
    pool_size = len(pool)
    used: set[tuple[bool, ...]] = set()
    iterations: list[AdaptiveIteration] = []
    prediction_count = 0
    actual_count = 0

    while len(survivors) > 1:
        if len(iterations) >= max_tests:
            status, reason = AdaptiveStatus.BUDGET_EXHAUSTED, "Adaptive test-vector budget was exhausted before a unique hypothesis remained."
            break
        remaining_candidates = [v for v in pool if _key(v, input_order) not in used]
        if not remaining_candidates:
            status = AdaptiveStatus.AMBIGUOUS if exhaustive else AdaptiveStatus.POOL_EXHAUSTED
            reason = ("The exhaustive input space contains no unused vector that separates the remaining hypotheses."
                      if exhaustive else "The sampled candidate pool was exhausted; no unique diagnosis is supported.")
            break

        best = None
        best_score = None
        best_signatures = None
        budget_blocked = False
        for vector_index, vector in enumerate(remaining_candidates):
            key = _key(vector, input_order)
            signatures: dict[str, tuple[tuple[Signal, bool], ...]] = {}
            missing = [h for h in survivors if (h, key) not in prediction_cache]
            if prediction_count + len(missing) > max_prediction_simulations:
                budget_blocked = True
                continue
            for hypothesis in missing:
                predicted = CircuitSimulator.simulate(model_cache[hypothesis], vector.as_dict()).output_values
                prediction_cache[(hypothesis, key)] = tuple(predicted.items())
                prediction_count += 1
            for hypothesis in survivors:
                signatures[hypothesis.label] = prediction_cache[(hypothesis, key)]
            score = score_partition(signatures, estimated_cost=len(missing))
            # Stable order resolves exact ties; no stochastic selection.
            order_key = (score.largest_partition, -score.separated_pairs,
                         score.estimated_cost, vector_index)
            if best_score is None or order_key < best_score:
                best_score, best, best_signatures = order_key, vector, signatures
        if budget_blocked:
            status, reason = AdaptiveStatus.BUDGET_EXHAUSTED, (
                "Prediction-simulation budget ended before every remaining candidate could be compared fairly.")
            break
        if best is None:
            status, reason = AdaptiveStatus.BUDGET_EXHAUSTED, "No valid candidate vector could be evaluated."
            break
        score = score_partition(best_signatures, estimated_cost=0)
        if score.separated_pairs == 0:
            status = AdaptiveStatus.AMBIGUOUS if exhaustive else AdaptiveStatus.POOL_EXHAUSTED
            reason = ("No vector in the exhaustive input space distinguishes the remaining hypotheses."
                      if exhaustive else "No vector in the sampled candidate pool distinguishes the remaining hypotheses.")
            break

        key = _key(best, input_order)
        used.add(key)
        actual_map = CircuitSimulator.simulate(faulty, best.as_dict()).output_values
        actual = tuple((signal, actual_map[signal]) for signal in output_order)
        actual_count += 1
        eliminated = tuple(h for h in survivors if best_signatures[h.label] != actual)
        survivors = tuple(h for h in survivors if best_signatures[h.label] == actual)
        selected_cost = best_score[2]
        reason_text = (f"Minimax partition: largest predicted group={score.largest_partition}; "
                       f"separated pairs={score.separated_pairs}; "
                       f"new prediction simulations={selected_cost}; deterministic tie-break applied.")
        iteration = AdaptiveIteration(len(iterations) + 1, best,
            tuple((label, signature) for label, signature in best_signatures.items()),
            actual, eliminated, survivors, score.largest_partition,
            score.separated_pairs, prediction_count, len(remaining_candidates),
            selected_cost, reason_text)
        iterations.append(iteration)
        emit(AdaptiveEvent("iteration", f"Executed adaptive vector {len(iterations)}.",
            iteration=iteration.iteration, vector=best,
            predicted_signatures=tuple((label, tuple((s.name, v) for s, v in sig)) for label, sig in best_signatures.items()),
            actual_signature=tuple((s.name, v) for s, v in actual),
            eliminated=tuple(h.label for h in eliminated),
            remaining=tuple(h.label for h in survivors), selection_reason=reason_text,
            candidate_vectors_evaluated=len(remaining_candidates),
            largest_partition=score.largest_partition,
            separated_pairs=score.separated_pairs,
            estimated_prediction_cost=selected_cost,
            prediction_simulations=prediction_count))
        if not survivors:
            status, reason = AdaptiveStatus.NO_VALID_HYPOTHESES, (
                "The observed faulty-circuit output matched none of the remaining supported hypotheses.")
            break
        if len(survivors) == 1:
            status, reason = AdaptiveStatus.UNIQUE, "One supported single-gate hypothesis remains consistent with all original and adaptive observations."
            break
    else:
        status, reason = AdaptiveStatus.UNIQUE, "One supported single-gate hypothesis remains."

    return AdaptiveResult(status, reason, hs, tuple(h for h in hs if h not in eliminated_initial),
        tuple(iterations), survivors, eliminated_initial, pool_size, exhaustive,
        prediction_count, actual_count, time.perf_counter() - start)
