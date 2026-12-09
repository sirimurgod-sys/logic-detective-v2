"""Vector planning for the integrated pipeline.

Stage 4 (repair) needs *training* vectors, Stage 4 draws its own *fresh*
vectors outside the training set, and Stage 5 needs a *holdout* set that
overlaps neither. The helpers here keep those three sets disjoint.
"""

import random
from collections.abc import Collection, Iterable

from circuitcheck.core import Circuit, Signal
from circuitcheck.simulation import (
    TestVector,
    generate_pattern_test_vectors,
    generate_random_test_vectors,
)


def vector_index(vector: TestVector, signals: tuple[Signal, ...]) -> int:
    """Integer index of a vector, most significant bit first (same as Stage 4)."""
    values = dict(vector.assignments)
    index = 0
    for signal in signals:
        index = (index << 1) | int(values[signal])
    return index


def index_to_vector(signals: tuple[Signal, ...], index: int) -> TestVector:
    width = len(signals)
    return TestVector(tuple(
        (signal, bool((index >> (width - offset - 1)) & 1))
        for offset, signal in enumerate(signals)
    ))


def sample_vectors(
    circuit: Circuit, count: int, *, seed: int, exclude: Collection[int] = (),
) -> tuple[TestVector, ...]:
    """Up to ``count`` unique reproducible vectors whose indexes are not in ``exclude``."""
    signals = tuple(circuit.primary_inputs)
    total = 1 << len(signals)
    blocked = set(exclude)
    count = min(count, total - len(blocked))
    if count <= 0:
        return ()
    rng = random.Random(seed)
    if total <= 1 << 16:
        pool = [i for i in range(total) if i not in blocked]
        chosen = rng.sample(pool, count)
    else:
        chosen_set: set[int] = set()
        while len(chosen_set) < count:
            candidate = rng.getrandbits(len(signals))
            if candidate not in blocked:
                chosen_set.add(candidate)
        chosen = sorted(chosen_set)
        rng.shuffle(chosen)
    return tuple(index_to_vector(signals, i) for i in chosen)


def initial_detection_vectors(circuit: Circuit, count: int, seed: int) -> tuple[TestVector, ...]:
    """Corner/walking patterns followed by seeded random vectors, without duplicates."""
    patterns = generate_pattern_test_vectors(circuit)
    randoms = generate_random_test_vectors(
        circuit, min(count, 1 << len(circuit.primary_inputs)), seed=seed)
    seen: dict[tuple, TestVector] = {}
    for vector in (*patterns, *randoms):
        seen.setdefault(vector.assignments, vector)
    return tuple(seen.values())


def split_exhaustive(
    vectors: Iterable[TestVector], failing: Iterable[TestVector], seed: int, *,
    training_share: float = 0.25, holdout_share: float = 0.25,
) -> tuple[tuple[TestVector, ...], int, int]:
    """Choose Stage 4 training vectors from a complete input space.

    Returns ``(training, fresh_count, holdout_count)``. By default a quarter of the
    space trains, a quarter is held back for Stage 5, and Stage 4 verifies on the
    rest. The training set always contains at least one failing vector, because
    repair refuses to run without failing evidence, and at least one vector is
    always left for Stage 4's own fresh re-verification.
    """
    order = list(vectors)
    total = len(order)
    if total < 2:
        raise ValueError("At least two vectors are needed to split a vector space")
    random.Random(seed).shuffle(order)
    if total == 2:  # a one-input circuit: one vector to train on, one to re-verify, none to hold out
        holdout, training_size = 0, 1
    else:
        holdout = max(1, int(total * holdout_share))
        training_size = max(1, int(total * training_share))
        if training_size + holdout > total - 1:  # keep at least one fresh vector
            training_size = max(1, total - 1 - holdout)
            holdout = total - 1 - training_size
    failing_keys = {vector.assignments for vector in failing}
    if not any(v.assignments in failing_keys for v in order[:training_size]):
        for position in range(training_size, total):
            if order[position].assignments in failing_keys:
                order[position], order[training_size - 1] = order[training_size - 1], order[position]
                break
    return tuple(order[:training_size]), total - training_size - holdout, holdout
