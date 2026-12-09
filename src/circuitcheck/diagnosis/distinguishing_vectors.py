"""Lightweight diagnostic distinguishing-vector generation (DTPG-inspired)."""
from dataclasses import dataclass
from collections import Counter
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
    candidate_vectors: Iterable[TestVector] | None = None,
) -> DistinguishingVectorResult:
    """Greedily select vectors separating predicted PO behaviours of hypotheses.

    By default this enumerates the complete input space subject to
    ``max_vectors``. When ``candidate_vectors`` is supplied (needed for circuits
    whose input space is too large to enumerate), selection is restricted to
    that pool and the result is marked ``exhaustive=False``: pairs that the pool
    cannot separate are reported as unresolved, which is not proof that they are
    equivalent. This is not a SAT-based or industrial DTPG algorithm.
    """
    if isinstance(max_vectors, bool) or not isinstance(max_vectors, int) or max_vectors < 1:
        raise ValueError("max_vectors must be a positive integer")
    if max_results is not None and (isinstance(max_results, bool) or not isinstance(max_results, int) or max_results < 0):
        raise ValueError("max_results must be a non-negative integer or None")
    hs = tuple(hypotheses)
    exhaustive = candidate_vectors is None
    if len(hs) < 2:
        return DistinguishingVectorResult((), hs, (), exhaustive)
    if exhaustive:
        vectors = generate_test_vectors(reference, max_vectors=max_vectors)
    else:
        vectors = tuple(candidate_vectors)
    # Apply each hypothesis once; rebuilding the circuit per vector is wasteful.
    hypothesis_circuits = {h.label: h.apply(reference) for h in hs}
    candidates: list[tuple[TestVector, dict[str, tuple[tuple[Signal, bool], ...]]]] = []
    for vector in vectors:
        predictions: dict[str, tuple[tuple[Signal, bool], ...]] = {}
        for h in hs:
            candidate = hypothesis_circuits[h.label]
            outputs = CircuitSimulator.simulate(candidate, vector.as_dict()).output_values
            predictions[h.label] = tuple(outputs.items())
        candidates.append((vector, predictions))
    # Partition refinement: hypotheses that behaved identically on every selected
    # vector share a class, so the still-unseparated pairs are exactly the pairs
    # inside a class. Scoring a vector then costs O(hypotheses), not O(pairs).
    classes: list[list[int]] = [list(range(len(hs)))]
    selected: list[DistinguishingVector] = []
    while candidates and (max_results is None or len(selected) < max_results):
        best_index, best_gain = -1, 0
        for index, (_, predictions) in enumerate(candidates):
            gain = 0
            for members in classes:
                if len(members) < 2:
                    continue
                groups = Counter(predictions[hs[i].label] for i in members)
                gain += (len(members) * (len(members) - 1)
                         - sum(n * (n - 1) for n in groups.values())) // 2
            if gain > best_gain:
                best_index, best_gain = index, gain
        if best_index < 0:
            break
        vector, predictions = candidates.pop(best_index)
        separated_pairs: set[tuple[str, str]] = set()
        refined: list[list[int]] = []
        for members in classes:
            buckets: dict = {}
            for i in members:
                buckets.setdefault(predictions[hs[i].label], []).append(i)
            groups = list(buckets.values())
            for a in range(len(groups)):
                for b in range(a + 1, len(groups)):
                    for i in groups[a]:
                        for j in groups[b]:
                            low, high = (i, j) if i < j else (j, i)
                            separated_pairs.add((hs[low].label, hs[high].label))
            refined.extend(groups)
        classes = refined
        selected.append(DistinguishingVector(
            vector, tuple((label, output) for label, output in predictions.items()),
            tuple(sorted(separated_pairs))))
    unresolved = sorted(
        (hs[members[a]].label, hs[members[b]].label)
        for members in classes
        for a in range(len(members)) for b in range(a + 1, len(members)))
    return DistinguishingVectorResult(tuple(selected), hs, tuple(unresolved), exhaustive)
