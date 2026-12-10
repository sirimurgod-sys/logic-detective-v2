import pytest

from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal
from circuitcheck.adaptive import AdaptiveStatus, diagnose_adaptive, run_afts
from circuitcheck.diagnosis import generate_gate_substitution_hypotheses
from circuitcheck.simulation import TestVector, generate_test_vectors


def _circuits():
    golden = BenchParser.parse_text("INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n")
    faulty = Circuit(list(golden.primary_inputs), list(golden.primary_outputs),
        [Gate(GateType.OR, Signal("Y"), (Signal("A"), Signal("B")))])
    return golden, faulty


def _v(a, b):
    return TestVector(((Signal("A"), a), (Signal("B"), b)))


def test_afts_filters_original_evidence_before_selecting_new_vectors():
    golden, faulty = _circuits()
    hs = generate_gate_substitution_hypotheses(golden, ["Y"])
    events = []
    result = run_afts(golden, faulty, hs, [_v(False, True)], on_event=events.append)
    assert result.hypotheses_after_initial_evidence
    assert all(h.replacement_type in {GateType.OR, GateType.NAND, GateType.XOR}
               for h in result.hypotheses_after_initial_evidence)
    assert result.status is AdaptiveStatus.UNIQUE
    assert result.unique_hypothesis.replacement_type is GateType.OR
    assert result.actual_faulty_executions == len(result.iterations)
    assert result.iterations
    assert events[0].kind == "initial_filter"
    assert any(event.kind == "iteration" for event in events)


def test_afts_is_reproducible_and_avoids_repeating_original_vectors():
    golden, faulty = _circuits()
    hs = generate_gate_substitution_hypotheses(golden, ["Y"])
    initial = [_v(False, True)]
    first = run_afts(golden, faulty, hs, initial, seed=19)
    second = run_afts(golden, faulty, hs, initial, seed=19)
    assert [v.assignments for v in first.executed_vectors] == [v.assignments for v in second.executed_vectors]
    assert all(v.assignments != initial[0].assignments for v in first.executed_vectors)


def test_afts_budget_stop_is_explicit():
    golden, faulty = _circuits()
    hs = generate_gate_substitution_hypotheses(golden, ["Y"])
    result = run_afts(golden, faulty, hs, [_v(False, True)], max_prediction_simulations=0)
    assert result.status is AdaptiveStatus.BUDGET_EXHAUSTED
    assert result.actual_faulty_executions == 0


def test_afts_exhaustive_pool_reports_ambiguity_when_no_candidate_separates():
    golden, _faulty = _circuits()
    # Two hypotheses with identical output behaviour in this one-input buffer circuit.
    ref = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY = NOT(A)\n")
    faulty = Circuit(list(ref.primary_inputs), list(ref.primary_outputs),
        [Gate(GateType.BUF, Signal("Y"), (Signal("A"),))])
    hs = generate_gate_substitution_hypotheses(ref, ["Y"])
    # Initial evidence selects the NOT hypothesis, so construct a candidate set
    # with two deliberately equivalent models to test explicit ambiguity.
    from circuitcheck.diagnosis.hypotheses import FaultHypothesis
    equivalent = (FaultHypothesis(Signal("Y"), GateType.NOT, GateType.BUF),
                  FaultHypothesis(Signal("Y"), GateType.NOT, GateType.BUFF))
    result = run_afts(ref, faulty, equivalent, [], max_candidate_vectors=8)
    assert result.status is AdaptiveStatus.AMBIGUOUS
    assert len(result.remaining_hypotheses) == 2


def test_integrated_adaptive_diagnosis_uses_union_of_failure_cones():
    golden, faulty = _circuits()
    result = diagnose_adaptive(golden, faulty, [_v(False, True)])
    assert result.comparison.failed_count == 1
    assert result.rankings
    assert result.adaptive.status is AdaptiveStatus.UNIQUE
    assert result.remaining_hypotheses[0].replacement_type is GateType.OR


def test_candidate_vector_must_assign_every_input():
    golden, faulty = _circuits()
    hs = generate_gate_substitution_hypotheses(golden, ["Y"])
    bad = TestVector(((Signal("A"), False),))
    with pytest.raises(ValueError, match="each primary input"):
        run_afts(golden, faulty, hs, [], candidate_vectors=[bad])


def test_afts_normalizes_multi_output_signatures_by_signal_name():
    reference = BenchParser.parse_text(
        "INPUT(A)\nINPUT(B)\nOUTPUT(Y1)\nOUTPUT(Y2)\nY1 = AND(A,B)\nY2 = OR(A,B)\n"
    )
    faulty = Circuit(
        list(reference.primary_inputs),
        [Signal("Y2"), Signal("Y1")],
        [Gate(GateType.OR, Signal("Y1"), (Signal("A"), Signal("B"))),
         Gate(GateType.OR, Signal("Y2"), (Signal("A"), Signal("B")))],
    )
    hypotheses = generate_gate_substitution_hypotheses(reference, ["Y1"])
    result = run_afts(reference, faulty, hypotheses, [_v(False, True)])
    assert result.status is AdaptiveStatus.UNIQUE
    assert result.unique_hypothesis.gate_output == Signal("Y1")
    assert result.unique_hypothesis.replacement_type is GateType.OR


def test_stage4_repair_and_stage5_holdout_remain_separate_after_afts():
    from circuitcheck.repair import repair_from_diagnosis
    from circuitcheck.simulation import generate_pattern_test_vectors, generate_test_vectors
    from circuitcheck.verification import verify_repaired_circuit

    reference = BenchParser.parse_file("datasets/samples/full_adder.bench")
    gates = list(reference.gates)
    original = next(g for g in gates if g.output.name == "H")
    gates[gates.index(original)] = Gate(GateType.OR, original.output, original.inputs)
    faulty = Circuit(list(reference.primary_inputs), list(reference.primary_outputs), gates)
    diagnosis = diagnose_adaptive(reference, faulty, generate_pattern_test_vectors(reference)[:3])
    assert diagnosis.adaptive.status is AdaptiveStatus.UNIQUE
    assert diagnosis.remaining_hypotheses[0].gate_output == Signal("H")

    all_vectors = generate_test_vectors(reference, max_vectors=64)
    def vector_key(vector):
        values = dict(vector.assignments)
        return tuple(values[s] for s in reference.primary_inputs)
    used = {vector_key(v) for v in diagnosis.training_vectors}
    available = [v for v in all_vectors if vector_key(v) not in used]
    assert len(available) >= 2
    repair = repair_from_diagnosis(reference, faulty, diagnosis,
        diagnosis.training_vectors, fresh_vector_count=len(available) - 1, seed=2026)
    assert repair.accepted
    stage4_keys = {vector_key(v) for v in repair.verification_vectors}
    holdout = [v for v in available if vector_key(v) not in stage4_keys]
    final = verify_repaired_circuit(reference, repair, holdout[:1])
    assert final.passed
    assert vector_key(holdout[0]) not in used | stage4_keys


def test_sampled_pool_exhaustion_is_not_reported_as_proven_equivalence():
    from circuitcheck.diagnosis.hypotheses import FaultHypothesis
    reference = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY = NOT(A)\n")
    faulty = Circuit(list(reference.primary_inputs), list(reference.primary_outputs),
        [Gate(GateType.BUF, Signal("Y"), (Signal("A"),))])
    equivalent = (FaultHypothesis(Signal("Y"), GateType.NOT, GateType.BUF),
                  FaultHypothesis(Signal("Y"), GateType.NOT, GateType.BUFF))
    sampled = [TestVector(((Signal("A"), False),))]
    result = run_afts(reference, faulty, equivalent, [], candidate_vectors=sampled)
    assert result.status is AdaptiveStatus.POOL_EXHAUSTED
    assert len(result.remaining_hypotheses) == 2
    assert not result.candidate_pool_exhaustive


def test_no_valid_hypotheses_status_when_observation_matches_none():
    from circuitcheck.diagnosis.hypotheses import FaultHypothesis
    reference, faulty = _circuits()
    impossible = (FaultHypothesis(Signal("Y"), GateType.AND, GateType.NOR),)
    result = run_afts(reference, faulty, impossible, [_v(False, True)])
    assert result.status is AdaptiveStatus.NO_VALID_HYPOTHESES
    assert not result.remaining_hypotheses


def test_partition_score_prefers_balanced_worst_case_groups():
    from circuitcheck.adaptive import score_partition
    balanced = score_partition({"h1": 0, "h2": 0, "h3": 1, "h4": 1})
    unbalanced = score_partition({"h1": 0, "h2": 0, "h3": 0, "h4": 1})
    assert balanced.largest_partition == 2
    assert unbalanced.largest_partition == 3
    assert balanced.separated_pairs > unbalanced.separated_pairs
