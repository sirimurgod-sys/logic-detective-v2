"""Stage 5 independent final verification of a repaired circuit.

This layer checks an accepted Stage 4 repair against the golden reference on a
caller-supplied holdout set that is distinct from Stage 4's fresh verification
vectors. It is sampled verification, not a formal equivalence proof.
"""
from dataclasses import dataclass
from collections.abc import Iterable

from circuitcheck.core import Circuit
from circuitcheck.repair import RepairResult
from circuitcheck.simulation import (
    CircuitComparisonResult,
    TestVector,
    compare_circuits,
)


@dataclass(frozen=True, slots=True)
class FinalVerificationResult:
    """Evidence from the independent Stage 5 holdout verification."""

    passed: bool
    vectors: tuple[TestVector, ...]
    comparison: CircuitComparisonResult
    reason: str

    @property
    def checked_count(self) -> int:
        return len(self.comparison.cases)

    @property
    def passed_count(self) -> int:
        return self.comparison.passed_count

    @property
    def failed_count(self) -> int:
        return self.comparison.failed_count


def _vector_key(vector: TestVector, input_order) -> tuple[bool, ...]:
    values = dict(vector.assignments)
    if set(values) != set(input_order):
        raise ValueError("Each final verification vector must assign every primary input exactly once")
    return tuple(values[signal] for signal in input_order)


def verify_repaired_circuit(
    reference_circuit: Circuit,
    repair_result: RepairResult,
    verification_vectors: Iterable[TestVector],
) -> FinalVerificationResult:
    """Independently compare an accepted Stage 4 repair with the golden circuit.

    The caller must supply a non-empty holdout set. Vectors must be unique and
    must not overlap Stage 4's recorded fresh verification vectors. The caller
    is also responsible for keeping this holdout set separate from the Stage 4
    training vectors, which are not retained in ``RepairResult``.
    """
    if not isinstance(reference_circuit, Circuit):
        raise TypeError("reference_circuit must be a Circuit instance")
    if not isinstance(repair_result, RepairResult):
        raise TypeError("repair_result must be a RepairResult instance")
    vectors = tuple(verification_vectors)
    if not vectors:
        raise ValueError("At least one independent final verification vector is required")
    if any(not isinstance(vector, TestVector) for vector in vectors):
        raise TypeError("All final verification items must be TestVector instances")
    if not repair_result.accepted or repair_result.repaired_circuit is None:
        raise ValueError("Stage 5 cannot verify a repair that Stage 4 did not accept")

    input_order = tuple(reference_circuit.primary_inputs)
    keys = [_vector_key(vector, input_order) for vector in vectors]
    if len(set(keys)) != len(keys):
        raise ValueError("Final verification vectors must be unique")

    stage4_keys = {
        _vector_key(vector, input_order)
        for vector in repair_result.verification_vectors
    }
    training_keys = {
        _vector_key(vector, input_order)
        for vector in repair_result.training_vectors
    }
    if training_keys.intersection(keys):
        raise ValueError(
            "Final verification vectors must be separate from Stage 4 training vectors"
        )
    if stage4_keys.intersection(keys):
        raise ValueError(
            "Final verification vectors must be separate from Stage 4 fresh verification vectors"
        )

    comparison = compare_circuits(
        reference_circuit, repair_result.repaired_circuit, vectors
    )

    passed = comparison.failed_count == 0
    reason = (
        "Repaired circuit matched the golden circuit on every independent final verification vector."
        if passed else
        "Final verification found output mismatches; the repaired circuit must not be declared verified."
    )
    return FinalVerificationResult(passed, vectors, comparison, reason)


def render_final_verification_report(result: FinalVerificationResult) -> str:
    """Render concise Markdown evidence for the Stage 5 final verification."""
    if not isinstance(result, FinalVerificationResult):
        raise TypeError("result must be a FinalVerificationResult instance")
    lines = [
        "# CircuitCheck – Stage 5 Final Verification",
        "",
        f"**Status:** {'PASS' if result.passed else 'FAIL'}",
        f"**Vectors checked:** {result.checked_count}",
        f"**Vectors passed:** {result.passed_count}",
        f"**Vectors failed:** {result.failed_count}",
        "",
        result.reason,
        "",
        "## Per-vector evidence",
    ]
    for index, case in enumerate(result.comparison.cases, start=1):
        assignments = ", ".join(
            f"{signal.name}={int(value)}" for signal, value in case.vector.assignments
        )
        mismatches = ", ".join(signal.name for signal in case.mismatching_outputs) or "None"
        lines.append(
            f"- Vector {index}: `{assignments}` — {'PASS' if case.passed else 'FAIL'}; "
            f"mismatching outputs: {mismatches}"
        )
    lines.extend([
        "",
        "**Scope note:** This is independent sampled verification, not a formal proof "
        "of equivalence over every possible input combination.",
    ])
    return "\n".join(lines)
