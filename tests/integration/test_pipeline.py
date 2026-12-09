"""End-to-end behaviour of the integrated Logic Detective pipeline."""

import pytest

from circuitcheck import BenchParser
from circuitcheck.core import Circuit, Gate, GateType, Signal
from circuitcheck.faults import (
    enumerate_single_faults,
    functionally_equivalent,
    inject_gate_substitution,
    random_fault,
)
from circuitcheck.pipeline import (
    PipelineConfig,
    PipelineInputError,
    Verdict,
    render_summary,
    run_pipeline,
    run_pipeline_files,
)
from circuitcheck.parser import write_bench_file
from circuitcheck.pipeline.render import headline

SMALL = ["c17", "mux2", "mux4", "decoder3to8", "parity8", "comparator4", "adder4"]


def truth_key(fault):
    return (fault.gate_output, fault.replacement_type)


def candidate_keys(result):
    return {(h.gate_output, h.replacement_type) for h in result.localised}


@pytest.mark.parametrize("name", SMALL)
@pytest.mark.parametrize("seed", [0, 1, 2])
def test_injected_fault_is_always_among_the_candidates_and_never_misjudged(load, name, seed):
    golden = load(name)
    faulty, fault = random_fault(golden, seed=seed)
    result = run_pipeline(golden, faulty)

    # Exhaustive evidence means the true fault can never be ruled out.
    assert result.usage.mode == "exhaustive"
    assert result.verdict in (Verdict.FAULT_LOCALISED, Verdict.FAULT_AMBIGUOUS)
    assert truth_key(fault) in candidate_keys(result)
    assert fault.gate_output.name in result.fault_gates

    if result.verdict is Verdict.FAULT_LOCALISED:
        assert result.fault_gates == (fault.gate_output.name,)
    # An accepted repair must really restore the golden function.
    if result.repaired:
        assert functionally_equivalent(golden, result.repair.repaired_circuit)
        assert result.repair_verified
    # The independent netlist diff must never contradict a localised verdict.
    assert result.matches_netlist_diff in (True, None)


def test_a_unique_fault_is_localised_repaired_and_proved(load):
    golden = load("adder4")
    faulty, fault = inject_gate_substitution(golden, "fa2_p", "XNOR")
    result = run_pipeline(golden, faulty)

    assert result.verdict is Verdict.FAULT_LOCALISED
    assert result.fault_gates == ("fa2_p",)
    assert result.confidence == "high"
    assert result.repaired and result.repair_verified
    assert result.exhaustive_equivalent is True
    assert result.final_verification.passed
    assert result.matches_netlist_diff is True
    assert [s.status for s in result.stages] == ["ok"] * 5
    assert [s.stage for s in result.stages] == [f"Stage {i}" for i in range(1, 6)]


def test_the_three_vector_sets_never_overlap(load):
    """Stage 4 training, Stage 4 fresh vectors and the Stage 5 holdout must be disjoint."""
    from circuitcheck.pipeline.vectors import vector_index

    golden = load("adder4")
    faulty, _ = inject_gate_substitution(golden, "fa2_p", "XNOR")
    result = run_pipeline(golden, faulty)
    signals = tuple(golden.primary_inputs)
    train = {vector_index(v, signals) for v in result.repair.training_vectors}
    fresh = {vector_index(v, signals) for v in result.repair.verification_vectors}
    holdout = {vector_index(v, signals) for v in result.final_verification.vectors} \
        if hasattr(result.final_verification, "vectors") else set()
    assert train and fresh
    assert not train & fresh
    assert not holdout & (train | fresh)
    assert result.usage.training == len(train)
    assert result.usage.fresh == len(fresh)
    assert result.usage.holdout > 0


def test_an_identical_circuit_reports_no_fault_and_proves_equivalence(load):
    golden = load("c17")
    result = run_pipeline(golden, BenchParser.parse_text(_text(golden)))
    assert result.verdict is Verdict.NO_FAULT_DETECTED
    assert result.exhaustive_equivalent is True
    assert result.diagnosis is None and result.repair is None
    assert result.fault_gates == () and result.confidence is None
    assert [s.status for s in result.stages][2:] == ["skipped"] * 3


def test_no_fault_on_a_wide_circuit_does_not_claim_equivalence(load):
    golden = load("adder16")
    result = run_pipeline(golden, BenchParser.parse_text(_text(golden)))
    assert result.verdict is Verdict.NO_FAULT_DETECTED
    assert result.exhaustive_equivalent is None
    assert any("does not prove" in note for note in result.notes)


def test_two_gates_that_cannot_be_told_apart_give_an_ambiguous_verdict():
    golden = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\ng1 = BUF(A)\nY = BUF(g1)\n")
    faulty = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\ng1 = NOT(A)\nY = BUF(g1)\n")
    result = run_pipeline(golden, faulty)

    # Inverting g1 or inverting Y gives the same outputs, so the tool must not pick one.
    assert result.verdict is Verdict.FAULT_AMBIGUOUS
    assert set(result.fault_gates) == {"g1", "Y"}
    assert result.confidence == "medium"
    assert not result.repaired
    assert result.matches_netlist_diff is None


def test_a_rewired_gate_is_reported_as_outside_the_fault_model(load):
    golden = load("c17")
    gates = [Gate.create(GateType.NAND, "N16", ["N2", "N7"]) if g.output.name == "N16" else g
             for g in golden.gates]
    rewired = Circuit(list(golden.primary_inputs), list(golden.primary_outputs), gates)
    result = run_pipeline(golden, rewired)

    assert result.verdict is Verdict.OUT_OF_MODEL
    assert result.localised == () and result.fault_gates == ()
    assert result.repair is None and not result.repaired
    assert [s.status for s in result.stages][3:] == ["skipped", "skipped"]
    assert any("fault model" in note for note in result.notes)


def test_two_simultaneous_faults_are_not_blamed_on_one_gate(load):
    golden = load("adder4")
    once, _ = inject_gate_substitution(golden, "fa0_p", "XNOR")
    twice, _ = inject_gate_substitution(once, "fa3_g", "OR")
    result = run_pipeline(golden, twice)
    assert result.verdict is Verdict.OUT_OF_MODEL
    assert not result.repaired


def test_mismatched_interfaces_are_a_clear_input_error(load):
    with pytest.raises(PipelineInputError, match="same INPUT and OUTPUT"):
        run_pipeline(load("c17"), load("mux2"))


def test_a_golden_circuit_without_inputs_is_rejected():
    empty = Circuit([], [], [])
    with pytest.raises(PipelineInputError, match="no primary inputs"):
        run_pipeline(empty, empty)


def test_file_errors_are_reported_without_a_traceback(tmp_path, load):
    good = tmp_path / "good.bench"
    write_bench_file(load("c17"), good)
    with pytest.raises(PipelineInputError, match="File not found"):
        run_pipeline_files(good, tmp_path / "missing.bench")
    broken = tmp_path / "broken.bench"
    broken.write_text("INPUT(A)\nY = FROBNICATE(A)\n")
    with pytest.raises(PipelineInputError, match="Cannot read circuit"):
        run_pipeline_files(good, broken)


def test_run_from_files_matches_run_from_objects(tmp_path, load):
    golden = load("mux4")
    faulty, _ = random_fault(golden, seed=4)
    write_bench_file(golden, tmp_path / "g.bench")
    write_bench_file(faulty, tmp_path / "f.bench")
    from_files = run_pipeline_files(tmp_path / "g.bench", tmp_path / "f.bench")
    from_objects = run_pipeline(golden, faulty)
    assert from_files.fault_gates == from_objects.fault_gates
    assert from_files.verdict is from_objects.verdict


def test_results_are_deterministic_for_a_given_seed(load):
    golden = load("comparator4")
    faulty, _ = random_fault(golden, seed=9)
    a, b = run_pipeline(golden, faulty), run_pipeline(golden, faulty)
    assert a.fault_gates == b.fault_gates and a.usage == b.usage
    assert [h.label for h in a.localised] == [h.label for h in b.localised]


def test_every_single_fault_of_c17_is_found(load):
    """Exhaustive over the whole fault list of a real ISCAS circuit."""
    golden = load("c17")
    detected = 0
    for fault in enumerate_single_faults(golden):
        faulty = fault.apply(golden)
        result = run_pipeline(golden, faulty)
        if functionally_equivalent(golden, faulty):
            assert result.verdict is Verdict.NO_FAULT_DETECTED
            continue
        detected += 1
        assert truth_key(fault) in candidate_keys(result), fault.label
    assert detected > 0


# ---- larger circuits use sampled evidence -------------------------------------------

@pytest.mark.parametrize("name,gate,to", [
    ("adder8", "fa5_g", "OR"),
    ("adder16", "fa9_g", "OR"),
    ("multiplier4", "pp2_1", "NAND"),
])
def test_wide_circuits_are_diagnosed_from_sampled_vectors(load, name, gate, to):
    golden = load(name)
    faulty, fault = inject_gate_substitution(golden, gate, to)
    result = run_pipeline(golden, faulty)

    if name == "multiplier4":
        assert result.usage.mode == "exhaustive"
    else:
        assert result.usage.mode == "sampled"
        assert any("Sampled mode" in note for note in result.notes)
        assert result.exhaustive_equivalent is None
    assert result.verdict in (Verdict.FAULT_LOCALISED, Verdict.FAULT_AMBIGUOUS)
    assert truth_key(fault) in candidate_keys(result)


def test_sampled_repair_is_labelled_as_not_a_proof(load):
    golden = load("adder16")
    faulty, _ = inject_gate_substitution(golden, "fa9_g", "OR")
    result = run_pipeline(golden, faulty)
    if result.repaired:
        assert any("not a proof" in note for note in result.notes)


def equality_checker(width):
    """A == ~B: a fault inside it only shows when A is the complement of B (1 in 2^width)."""
    inputs = [f"A{i}" for i in range(width)] + [f"B{i}" for i in range(width)]
    gates = [Gate.create(GateType.NOT, f"nB{i}", [f"B{i}"]) for i in range(width)]
    gates += [Gate.create(GateType.XNOR, f"x{i}", [f"A{i}", f"nB{i}"]) for i in range(width)]
    gates.append(Gate.create(GateType.AND, "EQ", [f"x{i}" for i in range(width)]))
    return Circuit([Signal(n) for n in inputs], [Signal("EQ")], gates)


def test_known_blind_spot_a_rare_fault_is_missed_but_never_called_proven_clean():
    """Sampled mode can miss a fault that needs a 1-in-65,000 input. This is a real limit.

    The tool must at least refuse to present that as a proof of equivalence.
    """
    golden = equality_checker(16)
    faulty, _ = inject_gate_substitution(golden, "x7", "XOR")
    result = run_pipeline(golden, faulty)  # default seed

    assert result.verdict is Verdict.NO_FAULT_DETECTED  # the miss itself
    assert result.usage.mode == "sampled"
    assert result.exhaustive_equivalent is None          # no equivalence claim
    assert result.detection.failed_count == 0
    assert any("does not prove" in note for note in result.notes)
    assert "NOT proven" in headline(result)
    assert "NOT proven" in render_summary(result)


def test_the_same_fault_is_found_exhaustively_on_a_circuit_small_enough_to_enumerate():
    golden = equality_checker(5)  # 10 inputs: exhaustive mode
    faulty, fault = inject_gate_substitution(golden, "x3", "XOR")
    result = run_pipeline(golden, faulty)
    assert result.usage.mode == "exhaustive"
    assert result.verdict in (Verdict.FAULT_LOCALISED, Verdict.FAULT_AMBIGUOUS)
    assert truth_key(fault) in candidate_keys(result)


def test_pattern_vectors_are_tested_even_with_the_smallest_random_budget(load):
    golden = load("adder16")
    faulty, _ = inject_gate_substitution(golden, "fa15_h", "NAND")
    result = run_pipeline(golden, faulty, PipelineConfig(detection_vectors=1, max_detection_vectors=1))
    assert result.usage.detection > 32  # corner and walking patterns, not just 1 random vector
    assert result.verdict is not Verdict.NO_FAULT_DETECTED


def test_carry_gates_of_a_ripple_adder_have_undetectable_or_to_xor_faults(load):
    """OR -> XOR on a carry is functionally invisible: generate and propagate-carry are exclusive."""
    golden = load("adder8")
    faulty, _ = inject_gate_substitution(golden, "fa3_c", "XOR")
    assert functionally_equivalent(golden, faulty, max_inputs=17)
    assert run_pipeline(golden, faulty).verdict is Verdict.NO_FAULT_DETECTED


# ---- configuration -------------------------------------------------------------------

@pytest.mark.parametrize("kwargs", [
    {"seed": True}, {"seed": 1.5}, {"detection_vectors": 0}, {"fresh_vectors": -1},
    {"exhaustive_max_inputs": 21}, {"detection_vectors": 100, "max_detection_vectors": 10},
    {"holdout_vectors": True},
])
def test_invalid_configuration_is_rejected(kwargs):
    with pytest.raises(ValueError):
        PipelineConfig(**kwargs)


def test_exhaustive_threshold_switches_the_mode(load):
    golden = load("adder4")
    faulty, _ = inject_gate_substitution(golden, "fa2_p", "XNOR")
    forced = run_pipeline(golden, faulty, PipelineConfig(exhaustive_max_inputs=4))
    assert forced.usage.mode == "sampled"
    assert truth_key(_fault(golden, "fa2_p", "XNOR")) in candidate_keys(forced)


def _fault(golden, gate, to):
    return inject_gate_substitution(golden, gate, to)[1]


def _text(circuit):
    from circuitcheck.parser import circuit_to_bench
    return circuit_to_bench(circuit)


def test_a_small_training_slice_is_retried_when_diagnosis_was_already_unique(load):
    """mux2 has only 8 input combinations; a quarter of them cannot single out the repair."""
    golden = load("mux2")
    faulty, _ = inject_gate_substitution(golden, "t0", "NAND")
    result = run_pipeline(golden, faulty)
    stage4 = next(s for s in result.stages if s.stage == "Stage 4")
    assert result.verdict is Verdict.FAULT_LOCALISED and len(result.localised) == 1
    assert "retried with a larger training share" in stage4.detail
    assert result.repair_verified and result.exhaustive_equivalent is True


def test_an_unrepairable_but_located_fault_is_still_reported_as_located(load):
    """Location and repair are separate claims; failing the second must not hide the first."""
    golden = load("comparator4")
    faulty, fault = inject_gate_substitution(golden, "GT", "AND")
    result = run_pipeline(golden, faulty)
    assert result.fault_gates == ("GT",)
    assert not result.repair_verified
    assert "ambiguous" in result.repair.reason
    assert "repair: not applied" in render_summary(result)
