"""Vector planning helpers and the fault-injection campaign scorer."""

import pytest

from circuitcheck import BenchParser
from circuitcheck.core import Signal
from circuitcheck.campaign import classify, run_campaign, summarise
from circuitcheck.faults import enumerate_single_faults, inject_gate_substitution
from circuitcheck.pipeline import PipelineConfig, run_pipeline
from circuitcheck.pipeline.vectors import (
    index_to_vector,
    initial_detection_vectors,
    sample_vectors,
    split_exhaustive,
    vector_index,
)
from circuitcheck.simulation import generate_test_vectors


def test_vector_index_round_trips_and_is_msb_first(load):
    signals = tuple(load("adder4").primary_inputs)
    for index in (0, 1, 2 ** 8, 2 ** 9 - 1, 293):
        assert vector_index(index_to_vector(signals, index), signals) == index
    assert index_to_vector(signals, 1).assignments[-1][1] is True
    assert index_to_vector(signals, 1 << 8).assignments[0][1] is True


def test_sample_vectors_are_unique_deterministic_and_respect_exclusions(load):
    circuit = load("adder8")
    signals = tuple(circuit.primary_inputs)
    first = sample_vectors(circuit, 200, seed=4)
    again = sample_vectors(circuit, 200, seed=4)
    other = sample_vectors(circuit, 200, seed=5)
    assert first == again and first != other
    indexes = [vector_index(v, signals) for v in first]
    assert len(set(indexes)) == 200
    blocked = set(indexes[:100])
    fresh = sample_vectors(circuit, 200, seed=4, exclude=blocked)
    assert not {vector_index(v, signals) for v in fresh} & blocked


def test_sample_vectors_never_returns_more_than_exist(load):
    circuit = load("mux2")  # 3 inputs, 8 vectors
    signals = tuple(circuit.primary_inputs)
    assert len(sample_vectors(circuit, 100, seed=1)) == 8
    assert len(sample_vectors(circuit, 100, seed=1, exclude={0, 1, 2})) == 5
    assert sample_vectors(circuit, 5, seed=1, exclude=set(range(8))) == ()
    assert len({vector_index(v, signals) for v in sample_vectors(circuit, 100, seed=1)}) == 8


def test_wide_circuits_sample_without_enumerating(load):
    circuit = load("adder16")  # 2^33 vectors
    vectors = sample_vectors(circuit, 50, seed=9)
    assert len(vectors) == 50 and len(set(vectors)) == 50


def test_initial_detection_vectors_have_no_duplicates(load):
    vectors = initial_detection_vectors(load("adder4"), 100, seed=2)
    assert len({v.assignments for v in vectors}) == len(vectors)


def test_split_exhaustive_keeps_a_failing_vector_in_training_and_sizes_add_up(load):
    golden = load("c17")
    vectors = generate_test_vectors(golden, max_vectors=32)
    failing = [vectors[-1], vectors[-2]]
    for seed in range(20):
        training, fresh_count, holdout_count = split_exhaustive(vectors, failing, seed)
        assert any(v.assignments in {f.assignments for f in failing} for v in training)
        assert len(training) + fresh_count + holdout_count == 32
        assert fresh_count > 0 and holdout_count > 0


def test_split_exhaustive_rejects_empty_spaces_and_handles_two_vectors(load):
    with pytest.raises(ValueError):
        split_exhaustive([], [], 1)
    two = generate_test_vectors(BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY = BUF(A)\n"), max_vectors=2)
    training, fresh, holdout = split_exhaustive(two, [two[1]], 1)
    assert (len(training), fresh, holdout) == (1, 1, 0)
    assert training[0] == two[1]  # the failing vector must be the one trained on


@pytest.mark.parametrize("total", [3, 4, 5, 8, 9, 64, 512])
def test_split_exhaustive_always_leaves_fresh_and_holdout_vectors(total):
    from circuitcheck.simulation import TestVector
    vectors = [TestVector(((Signal("A"), bool(i & 1)), (Signal("B"), bool(i >> 1 & 1)), (Signal("C"), i > 3))) for i in range(total)]
    for shares in ((0.25, 0.25), (0.75, 0.125)):
        training, fresh, holdout = split_exhaustive(
            vectors, [vectors[-1]], 3, training_share=shares[0], holdout_share=shares[1])
        assert len(training) >= 1 and fresh >= 1 and holdout >= 1
        assert len(training) + fresh + holdout == total


# ---- campaign --------------------------------------------------------------------------

def test_classify_scores_each_outcome_correctly(load):
    golden = load("adder4")
    faulty, truth = inject_gate_substitution(golden, "fa2_p", "XNOR")
    result = run_pipeline(golden, faulty)
    assert classify(truth, result, equivalent=False) == "exact"

    wrong_truth = inject_gate_substitution(golden, "fa0_g", "OR")[1]
    assert classify(wrong_truth, result, equivalent=False) == "wrong"

    clean = run_pipeline(golden, golden)
    assert classify(truth, clean, equivalent=True) == "equivalent"
    assert classify(truth, clean, equivalent=False) == "missed"
    assert classify(truth, clean, equivalent=None) == "undetected"


def test_every_c17_fault_is_found_or_proved_invisible(load):
    outcomes = run_campaign(load("c17"), "c17", max_faults=None, seed=1)
    summary = summarise(outcomes)
    counts = summary["counts"]
    assert summary["faults"] == len(list(enumerate_single_faults(load("c17"))))
    assert counts["wrong"] == counts["out_of_model"] == counts["missed"] == counts["undetected"] == 0
    assert counts["exact"] + counts["gate_only"] + counts["ambiguous"] + counts["equivalent"] == summary["faults"]
    assert summary["detected"] == summary["faults"] - counts["equivalent"]


def test_campaign_is_reproducible(load):
    one = run_campaign(load("mux4"), "mux4", max_faults=10, seed=5)
    two = run_campaign(load("mux4"), "mux4", max_faults=10, seed=5)
    assert [(o.fault, o.category) for o in one] == [(o.fault, o.category) for o in two]
    assert len(one) == 10


def test_exact_and_gate_rates_are_consistent(load):
    summary = summarise(run_campaign(load("decoder3to8"), "decoder3to8", max_faults=None, seed=3))
    assert 0 <= summary["exact_rate"] <= summary["gate_rate"] <= 1
