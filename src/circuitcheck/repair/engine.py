"""Restricted single-gate substitution repair and fresh-vector verification."""
from dataclasses import dataclass
from collections.abc import Iterable
import random
from circuitcheck.core import Circuit
from circuitcheck.simulation import CircuitSimulator, TestVector, compare_circuits
from circuitcheck.diagnosis.hypotheses import FaultHypothesis, generate_gate_substitution_hypotheses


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


def _fresh_vectors(reference: Circuit, training: tuple[TestVector, ...], count: int, seed: int | None) -> tuple[TestVector, ...]:
    """Sample unique vectors outside the training set, without replacement."""
    width = len(reference.primary_inputs)
    total = 1 << width
    signals = tuple(reference.primary_inputs)
    excluded = set()
    for vector in training:
        values = dict(vector.assignments)
        if set(values) != set(signals):
            raise ValueError("Training vectors must assign every reference primary input")
        index = 0
        for signal in signals:
            index = (index << 1) | int(values[signal])
        excluded.add(index)
    available = total - len(excluded)
    if count > available:
        raise ValueError(f"Requested {count} fresh vectors, but only {available} unseen combinations remain")
    rng = random.Random(seed)
    selected: set[int] = set()
    for upper in range(available - count, available):
        candidate = rng.randrange(upper + 1)
        selected.add(upper if candidate in selected else candidate)
    # Map sampled positions in the complement to actual binary-vector indices.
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
    result = []
    for index in actual_indices:
        assignments = tuple((signal, bool((index >> (width - offset - 1)) & 1))
                            for offset, signal in enumerate(signals))
        result.append(TestVector(assignments))
    return tuple(result)


def attempt_repair(reference: Circuit, faulty: Circuit, suspect_signals: Iterable,
                   training_vectors: Iterable[TestVector], *, fresh_vector_count: int = 32,
                   seed: int | None = 2026) -> RepairResult:
    """Try arity-compatible single-gate substitutions; accept only unique fresh pass.

    The candidate is tested against golden outputs on training vectors and a
    separately generated fresh random sample. This is sampled verification,
    not formal equivalence checking.
    """
    training = tuple(training_vectors)
    if isinstance(fresh_vector_count, bool) or not isinstance(fresh_vector_count, int) or fresh_vector_count < 1:
        raise ValueError("fresh_vector_count must be a positive integer")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise ValueError("seed must be an integer or None")
    # Repair hypotheses describe substitutions of the currently faulty gate.
    hypotheses = generate_gate_substitution_hypotheses(faulty, suspect_signals)
    results = []
    accepted_circuits = []
    for hypothesis in hypotheses:
        candidate = hypothesis.apply(faulty)
        # A valid repair candidate should match golden, not merely reproduce a faulty DUT.
        training_pass = all(
            dict(CircuitSimulator.simulate(candidate, v.as_dict()).output_values)
            == dict(CircuitSimulator.simulate(reference, v.as_dict()).output_values)
            for v in training
        )
        if not training_pass:
            results.append(RepairCandidateResult(hypothesis, False, False, 0, 0))
            continue
        try:
            fresh = _fresh_vectors(reference, training, fresh_vector_count, seed)
        except ValueError as exc:
            return RepairResult(False, None, tuple(results), str(exc))
        fresh_comparison = compare_circuits(reference, candidate, fresh)
        fresh_pass = fresh_comparison.failed_count == 0
        results.append(RepairCandidateResult(hypothesis, True, fresh_pass,
                                             fresh_comparison.passed_count,
                                             fresh_comparison.failed_count))
        if fresh_pass:
            accepted_circuits.append(candidate)
    if len(accepted_circuits) == 1:
        return RepairResult(True, accepted_circuits[0], tuple(results),
                            "Exactly one candidate passed fresh-vector re-verification.")
    if len(accepted_circuits) > 1:
        return RepairResult(False, None, tuple(results),
                            "Multiple substitutions passed; repair is ambiguous and was not applied.")
    reason = ("No candidate matched the supplied training vectors."
              if not any(item.passed_training for item in results)
              else "No candidate passed fresh-vector re-verification.")
    return RepairResult(False, None, tuple(results), reason)
