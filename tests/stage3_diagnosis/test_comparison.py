import pytest

from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal
from circuitcheck.simulation import (
    CircuitComparisonError,
    TestVector,
    compare_circuits,
    generate_test_vectors,
)
from circuitcheck.tracing import Backtracer


def make_reference_and_faulty():
    reference = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        OUTPUT(SUM)
        OUTPUT(CARRY)
        SUM = XOR(A, B)
        CARRY = AND(A, B)
    """)
    faulty = Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("SUM"), Signal("CARRY")],
        gates=[
            Gate.create(GateType.AND, "SUM", ["A", "B"]),
            Gate.create(GateType.AND, "CARRY", ["A", "B"]),
        ],
    )
    return reference, faulty


def test_comparison_identifies_passing_and_failing_cases_and_preserves_evidence():
    reference, faulty = make_reference_and_faulty()
    vectors = generate_test_vectors(reference)
    result = compare_circuits(reference, faulty, vectors)

    assert result.passed_count == 1
    assert result.failed_count == 3
    assert len(result.cases) == 4
    failed = result.failed_cases[0]
    assert failed.vector in vectors
    assert failed.expected_outputs[Signal("SUM")] is True
    assert failed.actual_outputs[Signal("SUM")] is False
    assert failed.mismatching_outputs == (Signal("SUM"),)
    assert failed.expected_outputs[Signal("CARRY")] is False
    assert failed.actual_outputs[Signal("CARRY")] is False


def test_comparison_supports_multiple_outputs_and_output_order_differences():
    reference, faulty = make_reference_and_faulty()
    faulty.primary_outputs.reverse()
    result = compare_circuits(reference, faulty, generate_test_vectors(reference))
    assert result.failed_count == 3
    assert all(case.mismatching_outputs == (Signal("SUM"),) for case in result.failed_cases)
    assert tuple(result.failed_cases[0].expected_outputs) == (Signal("SUM"), Signal("CARRY"))


def test_comparison_can_trace_each_mismatching_primary_output_structurally():
    reference, faulty = make_reference_and_faulty()
    result = compare_circuits(reference, faulty, generate_test_vectors(reference))
    mismatch_outputs = {signal for case in result.failed_cases for signal in case.mismatching_outputs}
    traces = {signal: Backtracer(reference).trace_output(signal) for signal in mismatch_outputs}
    assert set(traces) == {Signal("SUM")}
    assert [gate.output for gate in traces[Signal("SUM")].gates] == [Signal("SUM")]
    assert set(traces[Signal("SUM")].primary_inputs) == {Signal("A"), Signal("B")}


def test_comparison_rejects_incompatible_circuits_and_invalid_vectors():
    reference, faulty = make_reference_and_faulty()
    wrong_inputs = Circuit([Signal("A")], [Signal("SUM"), Signal("CARRY")], [
        Gate.create(GateType.BUF, "SUM", ["A"]),
        Gate.create(GateType.BUF, "CARRY", ["A"]),
    ])
    with pytest.raises(CircuitComparisonError, match="primary-input"):
        compare_circuits(reference, wrong_inputs, [])

    wrong_outputs = Circuit([Signal("A"), Signal("B")], [Signal("SUM")], [
        Gate.create(GateType.XOR, "SUM", ["A", "B"]),
    ])
    with pytest.raises(CircuitComparisonError, match="primary-output"):
        compare_circuits(reference, wrong_outputs, [])

    with pytest.raises(CircuitComparisonError, match="Invalid comparison vectors"):
        compare_circuits(reference, faulty, [TestVector.from_mapping({"A": True})])


def test_identical_circuits_pass_every_test_case():
    reference, _ = make_reference_and_faulty()
    result = compare_circuits(reference, reference.copy(), generate_test_vectors(reference))
    assert result.passed_count == 4
    assert result.failed_count == 0
    assert all(case.passed for case in result.cases)


def test_random_and_pattern_vectors_integrate_with_golden_comparison():
    from circuitcheck.simulation import (
        generate_pattern_test_vectors,
        generate_random_test_vectors,
    )

    reference, faulty = make_reference_and_faulty()
    for vectors in (
        generate_random_test_vectors(reference, 4, seed=91),
        generate_pattern_test_vectors(reference),
    ):
        result = compare_circuits(reference, faulty, vectors)
        assert len(result.cases) == len(vectors)
        assert result.passed_count + result.failed_count == len(vectors)
        assert all(case.vector in vectors for case in result.cases)


def test_one_test_case_can_report_multiple_mismatching_primary_outputs():
    reference, _ = make_reference_and_faulty()
    faulty = Circuit(
        primary_inputs=[Signal("A"), Signal("B")],
        primary_outputs=[Signal("SUM"), Signal("CARRY")],
        gates=[
            Gate.create(GateType.AND, "SUM", ["A", "B"]),
            Gate.create(GateType.NAND, "CARRY", ["A", "B"]),
        ],
    )
    vector = TestVector.from_mapping({"A": True, "B": True})
    case = compare_circuits(reference, faulty, [vector]).failed_cases[0]
    assert case.mismatching_outputs == (Signal("SUM"), Signal("CARRY"))
    assert case.expected_outputs == {Signal("SUM"): False, Signal("CARRY"): True}
    assert case.actual_outputs == {Signal("SUM"): True, Signal("CARRY"): False}
