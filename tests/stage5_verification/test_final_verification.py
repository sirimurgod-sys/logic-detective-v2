import pytest

from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal
from circuitcheck.diagnosis import diagnose
from circuitcheck.repair import RepairResult, repair_from_diagnosis
from circuitcheck.simulation import TestVector
from circuitcheck.verification import (
    render_final_verification_report,
    verify_repaired_circuit,
)


def _vector(a, b, c):
    return TestVector((
        (Signal("A"), bool(a)),
        (Signal("B"), bool(b)),
        (Signal("C"), bool(c)),
    ))


def _workflow():
    reference = BenchParser.parse_text(
        "INPUT(A)\nINPUT(B)\nINPUT(C)\nOUTPUT(Y)\nY = AND(A,B,C)\n"
    )
    faulty = Circuit(
        list(reference.primary_inputs),
        list(reference.primary_outputs),
        [Gate(GateType.OR, Signal("Y"), (Signal("A"), Signal("B"), Signal("C")))],
    )
    training = (_vector(0, 0, 0), _vector(0, 0, 1), _vector(0, 1, 1), _vector(1, 1, 1))
    diagnosis = diagnose(reference, faulty, training)
    repair = repair_from_diagnosis(
        reference, faulty, diagnosis, training, fresh_vector_count=2, seed=1
    )
    assert repair.accepted
    return reference, faulty, repair


def test_stage5_end_to_end_independent_holdout_verification_passes():
    reference, faulty, repair = _workflow()
    # These are the two input combinations not used by training or Stage 4 fresh checks.
    holdout = (_vector(1, 0, 0), _vector(1, 0, 1))
    original_faulty_gates = tuple(faulty.gates)
    original_reference_gates = tuple(reference.gates)

    result = verify_repaired_circuit(reference, repair, holdout)

    assert result.passed
    assert result.checked_count == 2
    assert result.passed_count == 2
    assert result.failed_count == 0
    assert tuple(faulty.gates) == original_faulty_gates
    assert tuple(reference.gates) == original_reference_gates
    report = render_final_verification_report(result)
    assert "Status:** PASS" in report
    assert "formal proof" in report


def test_stage5_rejects_vectors_reused_from_stage4_fresh_verification():
    reference, _faulty, repair = _workflow()
    with pytest.raises(ValueError, match="separate from Stage 4"):
        verify_repaired_circuit(reference, repair, repair.verification_vectors[:1])



def test_stage5_rejects_vectors_reused_from_stage4_training():
    reference, _faulty, repair = _workflow()
    with pytest.raises(ValueError, match="separate from Stage 4 training"):
        verify_repaired_circuit(reference, repair, repair.training_vectors[:1])

def test_stage5_requires_nonempty_unique_and_complete_holdout_vectors():
    reference, _faulty, repair = _workflow()
    with pytest.raises(ValueError, match="At least one"):
        verify_repaired_circuit(reference, repair, ())
    with pytest.raises(ValueError, match="unique"):
        verify_repaired_circuit(reference, repair, (_vector(1, 0, 0), _vector(1, 0, 0)))
    incomplete = TestVector(((Signal("A"), True),))
    with pytest.raises(ValueError, match="every primary input"):
        verify_repaired_circuit(reference, repair, (incomplete,))


def test_stage5_refuses_unaccepted_stage4_repair():
    reference, _faulty, _repair = _workflow()
    rejected = RepairResult(False, None, (), "ambiguous")
    with pytest.raises(ValueError, match="did not accept"):
        verify_repaired_circuit(reference, rejected, (_vector(1, 0, 0),))


def test_stage5_reports_holdout_mismatch_as_failure():
    reference, _faulty, repair = _workflow()
    # Construct an accepted-shaped result with a wrong repaired circuit to ensure
    # Stage 5 independently detects an incorrect result rather than trusting Stage 4.
    wrong = Circuit(
        list(reference.primary_inputs),
        list(reference.primary_outputs),
        [Gate(GateType.OR, Signal("Y"), (Signal("A"), Signal("B"), Signal("C")))],
    )
    forged = RepairResult(True, wrong, repair.candidates, "claimed accepted",
                          verification_vectors=repair.verification_vectors)
    result = verify_repaired_circuit(reference, forged, (_vector(1, 0, 0),))
    assert not result.passed
    assert result.failed_count == 1
    assert "mismatches" in result.reason
    assert "Status:** FAIL" in render_final_verification_report(result)
