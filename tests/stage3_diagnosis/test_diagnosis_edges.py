import pytest
from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal
from circuitcheck.simulation import generate_test_vectors, generate_random_test_vectors
from circuitcheck.diagnosis import generate_gate_substitution_hypotheses, generate_distinguishing_vectors
from circuitcheck.repair import attempt_repair


def test_unary_substitutions_only_offer_unary_types():
    circuit = BenchParser.parse_text('INPUT(A)\nOUTPUT(Y)\nY = NOT(A)\n')
    hypotheses = generate_gate_substitution_hypotheses(circuit, ['Y'])
    assert {h.replacement_type for h in hypotheses} == {GateType.BUF, GateType.BUFF}


def test_distinguishing_vector_reports_no_pair_for_one_hypothesis():
    circuit = BenchParser.parse_text('INPUT(A)\nOUTPUT(Y)\nY = NOT(A)\n')
    hypotheses = generate_gate_substitution_hypotheses(circuit, ['Y'])[:1]
    result = generate_distinguishing_vectors(circuit, hypotheses)
    assert result.vectors == ()
    assert result.unresolved_pairs == ()


def test_repair_refuses_when_training_set_leaves_no_fresh_vectors():
    golden = BenchParser.parse_text('INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n')
    faulty = Circuit(list(golden.primary_inputs), list(golden.primary_outputs),
                     [Gate(GateType.OR, Signal('Y'), (Signal('A'), Signal('B')))])
    result = attempt_repair(golden, faulty, ['Y'], generate_test_vectors(golden),
                            fresh_vector_count=1)
    assert not result.accepted
    assert result.repaired_circuit is None
    assert 'unseen combinations' in result.reason


def test_random_training_vector_repair_does_not_reuse_training_vectors():
    golden = BenchParser.parse_text('INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n')
    faulty = Circuit(list(golden.primary_inputs), list(golden.primary_outputs),
                     [Gate(GateType.OR, Signal('Y'), (Signal('A'), Signal('B')))])
    training = generate_random_test_vectors(golden, 3, seed=11)
    result = attempt_repair(golden, faulty, ['Y'], training, fresh_vector_count=1, seed=7)
    assert result.accepted
    fresh_index = result.candidates[0].fresh_passed_count
    assert fresh_index == 1


def test_diagnosis_handles_multiple_primary_outputs():
    from circuitcheck.diagnosis import diagnose
    golden = BenchParser.parse_text('''INPUT(A)\nINPUT(B)\nOUTPUT(Y1)\nOUTPUT(Y2)\nY1 = AND(A,B)\nY2 = XOR(A,B)\n''')
    faulty = Circuit(list(golden.primary_inputs), list(golden.primary_outputs), [
        Gate(GateType.OR, Signal('Y1'), (Signal('A'), Signal('B'))),
        Gate(GateType.XNOR, Signal('Y2'), (Signal('A'), Signal('B'))),
    ])
    result = diagnose(golden, faulty, generate_test_vectors(golden))
    assert result.comparison.failed_count > 0
    assert {s.name for case in result.comparison.failed_cases for s in case.mismatching_outputs} == {'Y1', 'Y2'}


def test_invalid_distinguishing_search_limit_is_rejected():
    from circuitcheck.diagnosis import generate_distinguishing_vectors
    circuit = BenchParser.parse_text('INPUT(A)\nOUTPUT(Y)\nY = NOT(A)\n')
    hypotheses = generate_gate_substitution_hypotheses(circuit, ['Y'])
    with pytest.raises(ValueError):
        generate_distinguishing_vectors(circuit, hypotheses, max_vectors=0)


def test_diagnosis_report_can_include_repair_outcome():
    from circuitcheck.diagnosis import diagnose, render_diagnosis_report
    golden = BenchParser.parse_text('INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n')
    faulty = Circuit(list(golden.primary_inputs), list(golden.primary_outputs),
                     [Gate(GateType.OR, Signal('Y'), (Signal('A'), Signal('B')))])
    vectors = generate_random_test_vectors(golden, 3, seed=11)
    diagnosis = diagnose(golden, faulty, vectors)
    repair = attempt_repair(golden, faulty, ['Y'], vectors, fresh_vector_count=1, seed=7)
    report = render_diagnosis_report(diagnosis, repair)
    assert 'Repair and fresh-vector re-verification' in report
    assert 'Accepted: True' in report
