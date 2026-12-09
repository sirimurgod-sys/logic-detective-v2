"""Stage 4 restricted automatic repair and independent re-verification.

Repairs are single-gate, arity-compatible substitutions selected from Stage 3
ranked suspects. The golden circuit is never modified. A repair is accepted
only when exactly one independent candidate matches both training and fresh
verification vectors. This is sampled verification, not formal equivalence.
"""
from dataclasses import dataclass
from collections.abc import Iterable
import random

from circuitcheck.core import Circuit, Signal
from circuitcheck.simulation import (
    CircuitComparisonResult, CircuitSimulator, TestVector, compare_circuits,
)
from circuitcheck.diagnosis.hypotheses import (
    FaultHypothesis, generate_gate_substitution_hypotheses,
)


@dataclass(frozen=True, slots=True)
class RepairCandidateResult:
    hypothesis: FaultHypothesis
    passed_training: bool
    passed_fresh_verification: bool
    fresh_passed_count: int
    fresh_failed_count: int


@dataclass(frozen=True, slots=True)
class RepairResult:
    accepted: bool
    repaired_circuit: Circuit | None
    candidates: tuple[RepairCandidateResult, ...]
    reason: str
    suspect_signals: tuple[Signal, ...] = ()
    baseline_comparison: CircuitComparisonResult | None = None
    verification_vectors: tuple[TestVector, ...] = ()
    verification_comparison: CircuitComparisonResult | None = None
    training_vectors: tuple[TestVector, ...] = ()


def _fresh_vectors(
    reference: Circuit, training: tuple[TestVector, ...], count: int,
    seed: int | None,
) -> tuple[TestVector, ...]:
    """Sample unique vectors outside training, without replacement."""
    width = len(reference.primary_inputs)
    total = 1 << width
    signals = tuple(reference.primary_inputs)
    excluded = set()
    for vector in training:
        values = dict(vector.assignments)
        if set(values) != set(signals):
            raise ValueError("Training vectors must assign every reference primary input exactly once")
        index = 0
        for signal in signals:
            index = (index << 1) | int(values[signal])
        excluded.add(index)

    available = total - len(excluded)
    if count > available:
        raise ValueError(
            f"Requested {count} fresh vectors, but only {available} unseen combinations remain"
        )

    rng = random.Random(seed)
    selected: set[int] = set()
    for upper in range(available - count, available):
        candidate = rng.randrange(upper + 1)
        selected.add(upper if candidate in selected else candidate)

    # Map positions in the complement to actual binary-vector indices.
    excluded_sorted = sorted(excluded)
    actual_indices = []
    for position in selected:
        actual = position
        for blocked in excluded_sorted:
            if blocked <= actual:
                actual += 1
            else:
                break
        actual_indices.append(actual)

    return tuple(
        TestVector(tuple(
            (signal, bool((index >> (width - offset - 1)) & 1))
            for offset, signal in enumerate(signals)
        ))
        for index in sorted(actual_indices)
    )


def attempt_repair(
    reference: Circuit,
    faulty: Circuit,
    suspect_signals: Iterable,
    training_vectors: Iterable[TestVector],
    *,
    fresh_vector_count: int = 32,
    seed: int | None = 2026,
) -> RepairResult:
    """Try ranked/supplied suspects and accept only a unique fresh pass.

    Every candidate is applied to a copy of the faulty circuit. The original
    reference and faulty circuits are left unchanged.
    """
    training = tuple(training_vectors)
    suspects = tuple(suspect_signals)

    if not training:
        raise ValueError("At least one training vector is required for repair")
    if isinstance(fresh_vector_count, bool) or not isinstance(fresh_vector_count, int) or fresh_vector_count < 1:
        raise ValueError("fresh_vector_count must be a positive integer")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise ValueError("seed must be an integer or None")

    # This validates matching primary input/output interfaces and records
    # whether the supplied faulty circuit actually fails the training set.
    baseline = compare_circuits(reference, faulty, training)
    if baseline.failed_count == 0:
        return RepairResult(
            False, None, (), "Repair refused: no failing training evidence was supplied.",
            tuple(_as_signal(s) for s in suspects), baseline,
            training_vectors=training,
        )

    hypotheses = generate_gate_substitution_hypotheses(faulty, suspects)
    if not hypotheses:
        return RepairResult(
            False, None, (), "No supported single-gate substitution candidates were available.",
            tuple(_as_signal(s) for s in suspects), baseline,
            training_vectors=training,
        )

    candidate_circuits = []
    results = []
    for hypothesis in hypotheses:
        candidate = hypothesis.apply(faulty)
        training_comparison = compare_circuits(reference, candidate, training)
        passed_training = training_comparison.failed_count == 0
        candidate_circuits.append((hypothesis, candidate, passed_training))
        if not passed_training:
            results.append(RepairCandidateResult(hypothesis, False, False, 0, 0))

    training_passers = [
        (hypothesis, candidate)
        for hypothesis, candidate, passed in candidate_circuits if passed
    ]
    if not training_passers:
        return RepairResult(
            False, None, tuple(sorted(results, key=lambda item: hypotheses.index(item.hypothesis))), "No candidate matched the supplied training vectors.",
            tuple(_as_signal(s) for s in suspects), baseline,
            training_vectors=training,
        )

    try:
        fresh = _fresh_vectors(reference, training, fresh_vector_count, seed)
    except ValueError as exc:
        for hypothesis, _candidate in training_passers:
            results.append(RepairCandidateResult(hypothesis, True, False, 0, 0))
        return RepairResult(
            False, None, tuple(sorted(results, key=lambda item: hypotheses.index(item.hypothesis))), str(exc),
            tuple(_as_signal(s) for s in suspects), baseline,
            training_vectors=training,
        )

    accepted = []
    verification_by_hypothesis = {}
    for hypothesis, candidate in training_passers:
        verification = compare_circuits(reference, candidate, fresh)
        passed = verification.failed_count == 0
        results.append(RepairCandidateResult(
            hypothesis, True, passed,
            verification.passed_count, verification.failed_count,
        ))
        verification_by_hypothesis[hypothesis] = verification
        if passed:
            accepted.append((hypothesis, candidate, verification))

    if len(accepted) == 1:
        _hypothesis, repaired, verification = accepted[0]
        return RepairResult(
            True, repaired, tuple(sorted(results, key=lambda item: hypotheses.index(item.hypothesis))),
            "Exactly one candidate passed training and fresh-vector re-verification.",
            tuple(_as_signal(s) for s in suspects), baseline, fresh, verification,
            training_vectors=training,
        )
    if len(accepted) > 1:
        return RepairResult(
            False, None, tuple(sorted(results, key=lambda item: hypotheses.index(item.hypothesis))),
            "Multiple substitutions passed; repair is ambiguous and was not applied.",
            tuple(_as_signal(s) for s in suspects), baseline, fresh,
            training_vectors=training,
        )
    return RepairResult(
        False, None, tuple(sorted(results, key=lambda item: hypotheses.index(item.hypothesis))), "No candidate passed fresh-vector re-verification.",
        tuple(_as_signal(s) for s in suspects), baseline, fresh,
        training_vectors=training,
    )


def _as_signal(value) -> Signal:
    return Signal(value) if isinstance(value, str) else value


def repair_from_diagnosis(
    reference: Circuit,
    faulty: Circuit,
    diagnosis,
    training_vectors: Iterable[TestVector],
    *,
    fresh_vector_count: int = 32,
    seed: int | None = 2026,
) -> RepairResult:
    """Run restricted repair using the suspect gates ranked by Stage 3.

    All ranked suspects are considered in ranking order. If multiple distinct
    substitutions pass independent verification, the workflow refuses to
    choose arbitrarily.
    """
    ranked_suspects = tuple(item.gate.output for item in diagnosis.rankings)
    if not ranked_suspects:
        training = tuple(training_vectors)
        baseline = compare_circuits(reference, faulty, training)
        return RepairResult(
            False, None, (), "Diagnosis supplied no ranked suspect gates; repair was not attempted.",
            (), baseline, training_vectors=training,
        )
    return attempt_repair(
        reference, faulty, ranked_suspects, training_vectors,
        fresh_vector_count=fresh_vector_count, seed=seed,
    )
