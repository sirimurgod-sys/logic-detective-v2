import pytest

from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal
from circuitcheck.simulation import TestVector, generate_random_test_vectors
from circuitcheck.diagnosis import diagnose
from circuitcheck.repair import attempt_repair, repair_from_diagnosis


def _circuits():
    golden = BenchParser.parse_text(
        "INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n"
    )
    faulty = Circuit(
        list(golden.primary_inputs),
        list(golden.primary_outputs),
        [Gate(GateType.OR, Signal("Y"), (Signal("A"), Signal("B")))],
    )
    return golden, faulty


def test_stage4_repairs_from_stage3_ranked_suspects_and_preserves_inputs():
    golden, faulty = _circuits()
    training = (
        TestVector(((Signal("A"), False), (Signal("B"), False))),
        TestVector(((Signal("A"), False), (Signal("B"), True))),
        TestVector(((Signal("A"), True), (Signal("B"), True))),
    )
    diagnosis = diagnose(golden, faulty, training)
    original_faulty_gates = tuple(faulty.gates)
    original_golden_gates = tuple(golden.gates)

    result = repair_from_diagnosis(
        golden, faulty, diagnosis, training, fresh_vector_count=1, seed=7
    )

    assert result.accepted
    assert result.repaired_circuit is not None
    assert result.suspect_signals
    assert result.baseline_comparison.failed_count > 0
    assert len(result.verification_vectors) == 1
    assert result.verification_comparison.failed_count == 0
    assert tuple(faulty.gates) == original_faulty_gates
    assert tuple(golden.gates) == original_golden_gates


def test_stage4_refuses_repair_without_failing_training_evidence():
    golden, _faulty = _circuits()
    training = generate_random_test_vectors(golden, 4, seed=3)
    # A correct circuit compared with itself has no fault evidence.
    result = attempt_repair(
        golden, golden.copy(), ["Y"], training, fresh_vector_count=1, seed=2
    )
    assert not result.accepted
    assert result.repaired_circuit is None
    assert "no failing training evidence" in result.reason.lower()


def test_stage4_requires_training_vectors():
    golden, faulty = _circuits()
    with pytest.raises(ValueError, match="At least one training vector"):
        attempt_repair(golden, faulty, ["Y"], [], fresh_vector_count=1)


def test_stage4_diagnosis_with_no_ranked_suspects_does_not_repair():
    golden, faulty = _circuits()
    training = generate_random_test_vectors(golden, 3, seed=11)
    diagnosis = diagnose(golden, faulty, training)
    # Construct a minimal diagnosis-shaped object with no rankings.
    class EmptyDiagnosis:
        rankings = ()

    result = repair_from_diagnosis(golden, faulty, EmptyDiagnosis(), training)
    assert not result.accepted
    assert result.repaired_circuit is None
    assert "no ranked suspect" in result.reason.lower()



def test_stage4_rejects_ambiguous_equivalent_repairs():
    golden = BenchParser.parse_text(
        "INPUT(A)\nOUTPUT(Y)\nY = BUF(A)\n"
    )
    faulty = Circuit(
        list(golden.primary_inputs),
        list(golden.primary_outputs),
        [Gate(GateType.NOT, Signal("Y"), (Signal("A"),))],
    )
    training = (
        TestVector(((Signal("A"), False),)),
    )
    result = attempt_repair(
        golden, faulty, ["Y"], training, fresh_vector_count=1, seed=5
    )
    assert not result.accepted
    assert result.repaired_circuit is None
    assert "ambiguous" in result.reason.lower()
