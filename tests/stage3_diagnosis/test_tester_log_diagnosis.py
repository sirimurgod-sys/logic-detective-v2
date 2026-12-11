
from circuitcheck import BenchParser
from circuitcheck.innovation.tester_log import (
    TesterObservation as _TesterObservation,
)
from circuitcheck.diagnosis.tester_log_diagnosis import (
    compare_tester_observations,
    diagnose_tester_log,
)


def _golden_circuit():
    return BenchParser.parse_text(
        "INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n"
    )


def _matching_observations():
    return [
        _TesterObservation("T1", {"A": 0, "B": 0}, {"Y": 0}),
        _TesterObservation("T2", {"A": 0, "B": 1}, {"Y": 0}),
        _TesterObservation("T3", {"A": 1, "B": 0}, {"Y": 0}),
        _TesterObservation("T4", {"A": 1, "B": 1}, {"Y": 1}),
    ]


def _faulty_observations():
    return [
        _TesterObservation("T1", {"A": 0, "B": 0}, {"Y": 0}),
        _TesterObservation("T2", {"A": 0, "B": 1}, {"Y": 1}),
        _TesterObservation("T3", {"A": 1, "B": 0}, {"Y": 1}),
        _TesterObservation("T4", {"A": 1, "B": 1}, {"Y": 1}),
    ]


def test_matching_tester_outputs_pass():
    result = compare_tester_observations(
        _golden_circuit(), _matching_observations()
    )

    assert result.passed_count == 4
    assert result.failed_count == 0


def test_mismatching_tester_outputs_are_detected():
    result = compare_tester_observations(
        _golden_circuit(), _faulty_observations()
    )

    assert result.passed_count == 2
    assert result.failed_count == 2
    assert result.failed_cases[0].mismatching_outputs


def test_tester_log_diagnosis_identifies_or_hypothesis():
    result = diagnose_tester_log(
        _golden_circuit(), _faulty_observations()
    )

    assert result.comparison.failed_count == 2
    assert result.cpt.suspect_gates
    assert result.hypotheses
    assert any(
        hypothesis.replacement_type.value == "OR"
        for hypothesis in result.remaining_hypotheses
    )


def test_matching_outputs_return_no_fault_hypotheses():
    result = diagnose_tester_log(
        _golden_circuit(), _matching_observations()
    )

    assert result.comparison.failed_count == 0
    assert result.remaining_hypotheses == ()
