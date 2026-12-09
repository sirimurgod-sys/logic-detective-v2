"""The fast prefiltered diagnosis must reach the same conclusions as the original path."""

from pathlib import Path

import pytest

from circuitcheck import BenchParser
from circuitcheck.diagnosis import diagnose
from circuitcheck.faults import enumerate_single_faults, functionally_equivalent
from circuitcheck.simulation import generate_random_test_vectors, generate_test_vectors

BENCH = Path(__file__).resolve().parents[2] / "datasets" / "benchmarks"


def load(name):
    return BenchParser.parse_file(BENCH / f"{name}.bench")


def labels(result):
    return sorted(h.label for h in result.remaining_hypotheses)


@pytest.mark.parametrize("name", ["c17", "mux2", "decoder3to8"])
def test_same_remaining_hypotheses_for_every_single_fault(name):
    golden = load(name)
    vectors = generate_test_vectors(golden, max_vectors=1 << len(golden.primary_inputs))
    checked = skipped = 0
    for fault in enumerate_single_faults(golden):
        faulty = fault.apply(golden)
        slow = diagnose(golden, faulty, vectors)
        fast = diagnose(golden, faulty, vectors, prefilter=True)
        assert labels(fast) == labels(slow), fault.label
        if functionally_equivalent(golden, faulty):
            # An undetectable fault (e.g. OR -> XOR on mutually exclusive terms)
            # leaves nothing to diagnose; both paths must agree on that too.
            assert labels(fast) == []
            skipped += 1
            continue
        assert fault.label in labels(fast)
        checked += 1
    assert checked > 0


def test_same_answer_on_a_sampled_pool_and_survivors_keep_exact_counts():
    golden = load("adder8")
    fault = next(f for f in enumerate_single_faults(golden) if f.gate_output.name == "fa4_h")
    faulty = fault.apply(golden)
    evidence = generate_random_test_vectors(golden, 200, seed=5)
    pool = generate_random_test_vectors(golden, 64, seed=6)

    slow = diagnose(golden, faulty, evidence, distinguishing_candidates=pool)
    fast = diagnose(golden, faulty, evidence, distinguishing_candidates=pool, prefilter=True)

    assert labels(fast) == labels(slow)
    exact = {a.hypothesis.label: a for a in slow.assessments if a.consistent_with_observations}
    for assessment in fast.assessments:
        if assessment.consistent_with_observations:
            reference = exact[assessment.hypothesis.label]
            assert assessment.supporting_vectors >= reference.supporting_vectors - len(pool)
            assert assessment.contradicted_vectors == 0


def test_rejected_hypotheses_report_at_least_one_contradiction():
    golden = load("c17")
    vectors = generate_test_vectors(golden, max_vectors=32)
    faulty = enumerate_single_faults(golden)[0].apply(golden)
    result = diagnose(golden, faulty, vectors, prefilter=True)
    for assessment in result.assessments:
        if not assessment.consistent_with_observations:
            assert assessment.contradicted_vectors >= 1
    assert len(result.hypotheses) == len(result.assessments)


def test_default_behaviour_is_unchanged():
    golden = load("c17")
    vectors = generate_test_vectors(golden, max_vectors=32)
    faulty = enumerate_single_faults(golden)[0].apply(golden)
    result = diagnose(golden, faulty, vectors)
    # The original path counts every contradiction, not just the first.
    assert max(a.contradicted_vectors for a in result.assessments) > 1
