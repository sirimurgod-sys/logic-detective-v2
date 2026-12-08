from circuitcheck import BenchParser, Gate, GateType, Signal, Circuit
from circuitcheck.simulation import generate_test_vectors, compare_circuits
from circuitcheck.diagnosis import (run_cpt, generate_gate_substitution_hypotheses,
    generate_distinguishing_vectors, rank_gates, diagnose, render_diagnosis_report)
from circuitcheck.repair import attempt_repair


def _circuits():
    golden = BenchParser.parse_text('''INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n''')
    faulty = Circuit(list(golden.primary_inputs), list(golden.primary_outputs),
                     [Gate(GateType.OR, Signal('Y'), (Signal('A'), Signal('B')))])
    return golden, faulty


def test_cpt_and_intersection_find_structural_cone():
    golden, faulty = _circuits()
    result = run_cpt(golden, compare_circuits(golden, faulty, generate_test_vectors(golden)))
    assert [g.output.name for g in result.suspect_gates] == ['Y']
    assert [g.output.name for g in result.intersection_gates] == ['Y']


def test_hypotheses_and_distinguishing_vectors_separate_substitutions():
    golden, _ = _circuits()
    hypotheses = generate_gate_substitution_hypotheses(golden, ['Y'])
    result = generate_distinguishing_vectors(golden, hypotheses)
    assert len(hypotheses) == 5
    assert result.vectors
    assert all(item.distinguishes for item in result.vectors)


def test_simplified_scoap_ranking_has_deterministic_order():
    golden, _ = _circuits()
    ranked = rank_gates(golden)
    assert len(ranked) == 1
    assert ranked[0].rank == 1
    assert ranked[0].controllability_0 > 0
    assert ranked[0].observability >= 0


def test_integrated_diagnosis_and_report():
    golden, faulty = _circuits()
    result = diagnose(golden, faulty, generate_test_vectors(golden))
    report = render_diagnosis_report(result)
    assert result.comparison.failed_count == 2
    assert 'Diagnosis Report' in report
    assert 'Y' in report


def test_restricted_repair_uses_fresh_vectors():
    golden, faulty = _circuits()
    result = attempt_repair(golden, faulty, ['Y'],
                            __import__('circuitcheck.simulation', fromlist=['generate_random_test_vectors']).generate_random_test_vectors(golden, 3, seed=11),
                            fresh_vector_count=1, seed=7)
    assert result.accepted
    assert result.repaired_circuit is not None
    assert result.candidates[0].passed_fresh_verification
