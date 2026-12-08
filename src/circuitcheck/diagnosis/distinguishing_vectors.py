"""Lightweight diagnostic distinguishing-vector generation (DTPG-inspired)."""
from dataclasses import dataclass
from itertools import product
from collections.abc import Iterable

from circuitcheck.core import Circuit, Signal
from circuitcheck.simulation import TestVector, generate_test_vectors, CircuitSimulator
from .hypotheses import FaultHypothesis


@dataclass(frozen=True, slots=True)
class DistinguishingVector:
    vector: TestVector
    predicted_outputs: tuple[tuple[str, tuple[tuple[Signal, bool], ...]], ...]
    distinguishes: tuple[tuple[str, str], ...]


@dataclass(frozen=True, slots=True)
class DistinguishingVectorResult:
    vectors: tuple[DistinguishingVector, ...]
    hypotheses: tuple[FaultHypothesis, ...]
    unresolved_pairs: tuple[tuple[str, str], ...]
    exhaustive: bool


def generate_distinguishing_vectors(
    reference: Circuit, hypotheses: Iterable[FaultHypothesis], *,
    max_vectors: int = 65_536, max_results: int | None = None,
) -> DistinguishingVectorResult:
    """Greedily select vectors separating predicted PO behaviours of hypotheses.

    This lightweight implementation enumerates the complete input space subject
    to ``max_vectors``; it is not a SAT-based or industrial DTPG algorithm.
    """
    if isinstance(max_vectors, bool) or not isinstance(max_vectors, int) or max_vectors < 1:
        raise ValueError("max_vectors must be a positive integer")
    if max_results is not None and (isinstance(max_results, bool) or not isinstance(max_results, int) or max_results < 0):
        raise ValueError("max_results must be a non-negative integer or None")
    hs = tuple(hypotheses)
    if len(hs) < 2:
        return DistinguishingVectorResult((), hs, (), True)
    vectors = generate_test_vectors(reference, max_vectors=max_vectors)
    candidates: list[tuple[TestVector, dict[str, tuple[tuple[Signal, bool], ...]]]] = []
    for vector in vectors:
        predictions: dict[str, tuple[tuple[Signal, bool], ...]] = {}
        for h in hs:
            candidate = h.apply(reference)
            outputs = CircuitSimulator.simulate(candidate, vector.as_dict()).output_values
            predictions[h.label] = tuple(outputs.items())
        candidates.append((vector, predictions))
    all_pairs = {(hs[i].label, hs[j].label) for i in range(len(hs)) for j in range(i + 1, len(hs))}
    remaining = set(all_pairs)
    selected: list[DistinguishingVector] = []
    while remaining and candidates and (max_results is None or len(selected) < max_results):
        best_index = -1
        best_pairs: set[tuple[str, str]] = set()
        for index, (_, predictions) in enumerate(candidates):
            separated = {pair for pair in remaining if predictions[pair[0]] != predictions[pair[1]]}
            if len(separated) > len(best_pairs):
                best_index, best_pairs = index, separated
        if best_index < 0 or not best_pairs:
            break
        vector, predictions = candidates.pop(best_index)
        selected.append(DistinguishingVector(
            vector, tuple((label, output) for label, output in predictions.items()),
            tuple(sorted(best_pairs))))
        remaining.difference_update(best_pairs)
    return DistinguishingVectorResult(tuple(selected), hs, tuple(sorted(remaining)), True)
