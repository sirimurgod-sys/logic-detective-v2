"""Checks the partition-refinement distinguishing-vector search against a brute-force oracle."""

from pathlib import Path

import pytest

from circuitcheck import BenchParser
from circuitcheck.diagnosis.distinguishing_vectors import generate_distinguishing_vectors
from circuitcheck.diagnosis.hypotheses import generate_gate_substitution_hypotheses
from circuitcheck.simulation import CircuitSimulator, generate_random_test_vectors, generate_test_vectors

BENCH = Path(__file__).resolve().parents[2] / "datasets" / "benchmarks"


def _signature(circuit, vectors):
    return tuple(tuple(CircuitSimulator.simulate(circuit, v.as_dict()).output_values.items()) for v in vectors)


@pytest.mark.parametrize("name", ["c17", "mux4", "decoder3to8", "parity8"])
def test_unresolved_pairs_are_exactly_the_functionally_identical_pairs(name):
    circuit = BenchParser.parse_file(BENCH / f"{name}.bench")
    hypotheses = generate_gate_substitution_hypotheses(circuit, circuit.gates)
    vectors = generate_test_vectors(circuit, max_vectors=1 << len(circuit.primary_inputs))
    signatures = {h.label: _signature(h.apply(circuit), vectors) for h in hypotheses}

    expected = sorted(
        (a.label, b.label)
        for i, a in enumerate(hypotheses) for b in hypotheses[i + 1:]
        if signatures[a.label] == signatures[b.label]
    )
    result = generate_distinguishing_vectors(circuit, hypotheses)

    assert result.exhaustive is True
    assert sorted(result.unresolved_pairs) == expected


def test_every_selected_vector_separates_at_least_one_new_pair_and_pairs_are_not_repeated():
    circuit = BenchParser.parse_file(BENCH / "c17.bench")
    hypotheses = generate_gate_substitution_hypotheses(circuit, circuit.gates)
    result = generate_distinguishing_vectors(circuit, hypotheses)
    seen: set = set()
    for selected in result.vectors:
        pairs = set(selected.distinguishes)
        assert pairs, "a selected vector must separate something"
        assert not pairs & seen, "a pair should be reported only by the first vector that separates it"
        seen |= pairs


def test_each_reported_pair_really_differs_on_its_vector():
    circuit = BenchParser.parse_file(BENCH / "mux4.bench")
    hypotheses = generate_gate_substitution_hypotheses(circuit, circuit.gates)
    by_label = {h.label: h for h in hypotheses}
    result = generate_distinguishing_vectors(circuit, hypotheses)
    for selected in result.vectors:
        for left, right in selected.distinguishes:
            a = CircuitSimulator.simulate(by_label[left].apply(circuit), selected.vector.as_dict()).output_values
            b = CircuitSimulator.simulate(by_label[right].apply(circuit), selected.vector.as_dict()).output_values
            assert a != b


def test_candidate_pool_is_marked_non_exhaustive_and_never_invents_separation():
    circuit = BenchParser.parse_file(BENCH / "c17.bench")
    hypotheses = generate_gate_substitution_hypotheses(circuit, circuit.gates)
    full = generate_distinguishing_vectors(circuit, hypotheses)
    pool = generate_random_test_vectors(circuit, 3, seed=1)
    limited = generate_distinguishing_vectors(circuit, hypotheses, candidate_vectors=pool)

    assert limited.exhaustive is False
    # A small pool can only separate fewer pairs, so everything it leaves unresolved
    # includes everything the full search leaves unresolved.
    assert set(full.unresolved_pairs) <= set(limited.unresolved_pairs)
    assert len(limited.vectors) <= len(pool)


def test_fewer_than_two_hypotheses_needs_no_vectors():
    circuit = BenchParser.parse_file(BENCH / "c17.bench")
    one = generate_gate_substitution_hypotheses(circuit, circuit.gates)[:1]
    result = generate_distinguishing_vectors(circuit, one)
    assert result.vectors == () and result.unresolved_pairs == ()


def test_max_results_caps_the_number_of_vectors():
    circuit = BenchParser.parse_file(BENCH / "c17.bench")
    hypotheses = generate_gate_substitution_hypotheses(circuit, circuit.gates)
    assert len(generate_distinguishing_vectors(circuit, hypotheses, max_results=2).vectors) <= 2
