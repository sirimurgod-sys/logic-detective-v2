
from circuitcheck import BenchParser
from circuitcheck.innovation.tester_log import (
    TesterObservation as _TesterObservation,
)
from circuitcheck.diagnosis.tester_log_diagnosis import (
    compare_tester_observations,
    diagnose_tester_log,
)
from circuitcheck.diagnosis.hypotheses import (
    generate_gate_substitution_hypotheses,
)
from circuitcheck.adaptive.tester_log_afts import (
    recommend_next_tester_vector,
)
from circuitcheck.simulation import TestVector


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

def test_tester_log_afts_recommends_informative_vector():
    golden = BenchParser.parse_text(
        """
        INPUT(A)
        INPUT(B)
        OUTPUT(Y)
        Y = AND(A, B)
        """
    )

    hypotheses = generate_gate_substitution_hypotheses(
        golden, ["Y"]
    )

    result = recommend_next_tester_vector(
        golden,
        hypotheses,
    )

    assert result.status == "RECOMMENDED"
    assert result.recommended_vector is not None
    assert result.separated_pairs > 0
    assert "not physical measurements" in result.reason


def test_tester_log_afts_does_not_repeat_tested_vector():
    golden = BenchParser.parse_text(
        """
        INPUT(A)
        INPUT(B)
        OUTPUT(Y)
        Y = AND(A, B)
        """
    )

    hypotheses = generate_gate_substitution_hypotheses(
        golden, ["Y"]
    )

    first_result = recommend_next_tester_vector(
        golden, hypotheses
    )

    assert first_result.recommended_vector is not None

    result = recommend_next_tester_vector(
        golden,
        hypotheses,
        previously_tested_vectors=[
            first_result.recommended_vector
        ],
    )

    assert result.recommended_vector is not None
    assert (
        result.recommended_vector
        != first_result.recommended_vector
    )


def test_tester_log_afts_stops_when_one_hypothesis_remains():
    golden = BenchParser.parse_text(
        """
        INPUT(A)
        INPUT(B)
        OUTPUT(Y)
        Y = AND(A, B)
        """
    )

    hypotheses = generate_gate_substitution_hypotheses(
        golden, ["Y"]
    )

    result = recommend_next_tester_vector(
        golden,
        hypotheses[:1],
    )

    assert result.status == "UNIQUE"
    assert result.recommended_vector is None


def test_tester_log_afts_respects_prediction_budget():
    golden = BenchParser.parse_text(
        """
        INPUT(A)
        INPUT(B)
        OUTPUT(Y)
        Y = AND(A, B)
        """
    )

    hypotheses = generate_gate_substitution_hypotheses(
        golden, ["Y"]
    )

    result = recommend_next_tester_vector(
        golden,
        hypotheses,
        max_prediction_simulations=0,
    )

    assert result.status == "BUDGET_EXHAUSTED"
    assert result.recommended_vector is None

def test_tester_log_diagnosis_includes_afts_recommendation():
    result = diagnose_tester_log(
        _golden_circuit(),
        _faulty_observations(),
    )

    recommendation = result.next_test_recommendation

    assert recommendation is not None
    assert recommendation.status in {
        "RECOMMENDED",
        "UNIQUE",
        "POOL_EXHAUSTED",
        "BUDGET_EXHAUSTED",
        "AMBIGUOUS",
    }

    if recommendation.status == "RECOMMENDED":
        assert recommendation.recommended_vector is not None

        previously_tested = {
            case.vector for case in result.comparison.cases
        }
        assert recommendation.recommended_vector not in previously_tested

