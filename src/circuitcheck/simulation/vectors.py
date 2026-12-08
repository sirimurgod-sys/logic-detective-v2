"""Deterministic exhaustive test-vector generation and validation."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from itertools import product
import random
from types import MappingProxyType

from circuitcheck.core import Circuit, Signal

from .simulator import CircuitSimulator, SimulationResult


class TestVectorError(ValueError):
    """Raised for invalid or unsafe test-vector requests."""

    __test__ = False


@dataclass(frozen=True, slots=True)
class TestVector:
    """One complete primary-input assignment in circuit declaration order."""

    __test__ = False

    assignments: tuple[tuple[Signal, bool], ...]

    def __post_init__(self) -> None:
        seen: set[Signal] = set()
        for signal, value in self.assignments:
            if not isinstance(signal, Signal):
                raise TypeError("Test-vector keys must be Signal instances")
            if signal in seen:
                raise TestVectorError(f"Duplicate assignment for '{signal}'")
            if type(value) is not bool:
                raise TestVectorError(f"Test-vector value for '{signal}' must be boolean")
            seen.add(signal)

    @classmethod
    def from_mapping(cls, values: Mapping[Signal | str, bool]) -> "TestVector":
        converted: list[tuple[Signal, bool]] = []
        for key, value in values.items():
            signal = Signal(key) if isinstance(key, str) else key
            converted.append((signal, value))
        return cls(tuple(converted))

    def as_dict(self) -> Mapping[Signal, bool]:
        return MappingProxyType(dict(self.assignments))


@dataclass(frozen=True, slots=True)
class ExpectedOutput:
    """Expected primary-output values corresponding to one input vector."""

    vector: TestVector
    outputs: Mapping[Signal, bool]


def generate_test_vectors(
    circuit: Circuit, *, max_vectors: int = 65_536
) -> tuple[TestVector, ...]:
    """Generate all binary input combinations in deterministic declaration order.

    ``max_vectors`` prevents accidental exponential memory use. A zero-input
    circuit has one (empty) vector.
    """
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a Circuit instance")
    if isinstance(max_vectors, bool) or not isinstance(max_vectors, int) or max_vectors < 1:
        raise ValueError("max_vectors must be a positive integer")

    count = 1 << len(circuit.primary_inputs)
    if count > max_vectors:
        raise TestVectorError(
            f"Exhaustive generation requires {count} vectors, exceeding "
            f"the configured limit of {max_vectors}"
        )

    signals = tuple(circuit.primary_inputs)
    return tuple(
        TestVector(tuple(zip(signals, combination)))
        for combination in product((False, True), repeat=len(signals))
    )



def generate_random_test_vectors(
    circuit: Circuit, num_vectors: int, *, seed: int | None = None
) -> tuple[TestVector, ...]:
    """Generate a requested number of unique, reproducible random vectors.

    Sampling input-assignment indices without replacement guarantees uniqueness.
    A ``seed`` makes the selected vectors and their order reproducible.
    """
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a Circuit instance")
    if isinstance(num_vectors, bool) or not isinstance(num_vectors, int) or num_vectors < 0:
        raise ValueError("num_vectors must be a non-negative integer")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise ValueError("seed must be an integer or None")

    combination_count = 1 << len(circuit.primary_inputs)
    if num_vectors > combination_count:
        raise TestVectorError(
            f"Requested {num_vectors} unique vectors, but only "
            f"{combination_count} combinations are available"
        )

    rng = random.Random(seed)
    # Floyd's sampling algorithm supports combination spaces larger than
    # sys.maxsize, unlike sampling directly from range(combination_count).
    selected: set[int] = set()
    for upper_bound in range(combination_count - num_vectors, combination_count):
        candidate = rng.randrange(upper_bound + 1)
        selected.add(upper_bound if candidate in selected else candidate)
    indices = list(selected)
    rng.shuffle(indices)
    signals = tuple(circuit.primary_inputs)
    width = len(signals)
    return tuple(
        TestVector(tuple(
            (signal, bool((index >> (width - position - 1)) & 1))
            for position, signal in enumerate(signals)
        ))
        for index in indices
    )


def generate_pattern_test_vectors(circuit: Circuit) -> tuple[TestVector, ...]:
    """Generate standard deterministic patterns, removing duplicate vectors.

    The order is all-zero, all-one, alternating 0/1 and 1/0, walking-1,
    then walking-0. Walking patterns move across primary inputs in declaration
    order. Duplicate patterns (possible for very small widths) are emitted once.
    """
    if not isinstance(circuit, Circuit):
        raise TypeError("circuit must be a Circuit instance")

    signals = tuple(circuit.primary_inputs)
    width = len(signals)
    patterns: list[tuple[bool, ...]] = [
        (False,) * width,
        (True,) * width,
        tuple(position % 2 == 1 for position in range(width)),
        tuple(position % 2 == 0 for position in range(width)),
    ]
    patterns.extend(
        tuple(position == walking_index for position in range(width))
        for walking_index in range(width)
    )
    patterns.extend(
        tuple(position != walking_index for position in range(width))
        for walking_index in range(width)
    )

    unique: dict[tuple[bool, ...], TestVector] = {}
    for pattern in patterns:
        unique.setdefault(
            pattern, TestVector(tuple(zip(signals, pattern)))
        )
    return tuple(unique.values())


def validate_test_vectors(
    circuit: Circuit, vectors: Iterable[TestVector]
) -> tuple[SimulationResult, ...]:
    """Simulate every vector, rejecting incomplete, extra, or invalid assignments."""
    results: list[SimulationResult] = []
    for index, vector in enumerate(vectors):
        if not isinstance(vector, TestVector):
            raise TestVectorError(f"Item {index} is not a TestVector")
        try:
            results.append(CircuitSimulator.simulate(circuit, vector.as_dict()))
        except (TypeError, ValueError) as exc:
            raise TestVectorError(f"Invalid test vector at index {index}: {exc}") from exc
    return tuple(results)


def generate_expected_outputs(
    circuit: Circuit, vectors: Iterable[TestVector]
) -> tuple[ExpectedOutput, ...]:
    """Calculate and associate expected primary outputs for each input vector."""
    vector_list = tuple(vectors)
    results = validate_test_vectors(circuit, vector_list)
    return tuple(
        ExpectedOutput(vector, result.output_values)
        for vector, result in zip(vector_list, results)
    )
