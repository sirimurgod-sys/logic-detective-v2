"""Golden-reference versus faulty-circuit simulation and comparison."""

from collections.abc import Iterable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

from circuitcheck.core import Circuit, Signal

from .vectors import TestVector, validate_test_vectors


class CircuitComparisonError(ValueError):
    """Raised when two circuits or their comparison vectors are incompatible."""


@dataclass(frozen=True, slots=True)
class TestCaseComparison:
    """Comparison evidence for one applied input vector."""

    vector: TestVector
    expected_outputs: Mapping[Signal, bool]
    actual_outputs: Mapping[Signal, bool]
    mismatching_outputs: tuple[Signal, ...]

    @property
    def passed(self) -> bool:
        return not self.mismatching_outputs


@dataclass(frozen=True, slots=True)
class CircuitComparisonResult:
    """Immutable aggregate result for a collection of test vectors."""

    cases: tuple[TestCaseComparison, ...]

    @property
    def passed_cases(self) -> tuple[TestCaseComparison, ...]:
        return tuple(case for case in self.cases if case.passed)

    @property
    def failed_cases(self) -> tuple[TestCaseComparison, ...]:
        return tuple(case for case in self.cases if not case.passed)

    @property
    def passed_count(self) -> int:
        return len(self.passed_cases)

    @property
    def failed_count(self) -> int:
        return len(self.failed_cases)


def compare_circuits(
    reference_circuit: Circuit, faulty_circuit: Circuit, vectors: Iterable[TestVector]
) -> CircuitComparisonResult:
    """Apply identical vectors to both circuits and compare declared outputs.

    Both circuits must expose the same primary-input and primary-output signal
    names. Output declaration order may differ; comparisons are name-based.
    """
    if not isinstance(reference_circuit, Circuit) or not isinstance(faulty_circuit, Circuit):
        raise TypeError("reference_circuit and faulty_circuit must be Circuit instances")

    reference_inputs = set(reference_circuit.primary_inputs)
    faulty_inputs = set(faulty_circuit.primary_inputs)
    if reference_inputs != faulty_inputs:
        raise CircuitComparisonError("Circuits must have identical primary-input signals")

    reference_outputs = set(reference_circuit.primary_outputs)
    faulty_outputs = set(faulty_circuit.primary_outputs)
    if reference_outputs != faulty_outputs:
        raise CircuitComparisonError("Circuits must have identical primary-output signals")

    try:
        vector_list = tuple(vectors)
        reference_results = validate_test_vectors(reference_circuit, vector_list)
        faulty_results = validate_test_vectors(faulty_circuit, vector_list)
    except (TypeError, ValueError) as exc:
        raise CircuitComparisonError(f"Invalid comparison vectors: {exc}") from exc

    cases: list[TestCaseComparison] = []
    for vector, reference_result, faulty_result in zip(
        vector_list, reference_results, faulty_results
    ):
        expected = reference_result.output_values
        actual = faulty_result.output_values
        mismatches = tuple(
            output for output in reference_circuit.primary_outputs
            if expected[output] != actual[output]
        )
        cases.append(TestCaseComparison(
            vector=vector,
            expected_outputs=MappingProxyType(dict(expected)),
            actual_outputs=MappingProxyType(dict(actual)),
            mismatching_outputs=mismatches,
        ))
    return CircuitComparisonResult(tuple(cases))
