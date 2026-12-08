import pytest

from circuitcheck import BenchParser, Signal
from circuitcheck.simulation import (
    TestVector,
    TestVectorError,
    generate_expected_outputs,
    generate_test_vectors,
    validate_test_vectors,
)


def test_generates_all_vectors_in_primary_input_declaration_order():
    circuit = BenchParser.parse_text("""
        INPUT(B)
        INPUT(A)
        OUTPUT(Y)
        Y = XOR(A, B)
    """)
    vectors = generate_test_vectors(circuit)
    assert len(vectors) == 4
    assert [tuple(vector.as_dict().values()) for vector in vectors] == [
        (False, False), (False, True), (True, False), (True, True)
    ]
    assert tuple(vectors[0].as_dict()) == (Signal("B"), Signal("A"))


def test_zero_input_circuit_has_one_empty_vector():
    from circuitcheck import Circuit

    circuit = Circuit([], [], [])
    assert len(generate_test_vectors(circuit)) == 1
    assert dict(generate_test_vectors(circuit)[0].as_dict()) == {}


def test_generation_limit_prevents_unbounded_exhaustive_generation():
    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        INPUT(C)
        OUTPUT(Y)
        Y = AND(A, B, C)
    """)
    with pytest.raises(TestVectorError, match="8 vectors"):
        generate_test_vectors(circuit, max_vectors=4)
    with pytest.raises(ValueError, match="positive integer"):
        generate_test_vectors(circuit, max_vectors=0)


def test_validates_vectors_and_generates_expected_outputs():
    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        OUTPUT(SUM)
        OUTPUT(CARRY)
        SUM = XOR(A, B)
        CARRY = AND(A, B)
    """)
    vectors = generate_test_vectors(circuit)
    assert len(validate_test_vectors(circuit, vectors)) == 4
    expected = generate_expected_outputs(circuit, vectors)
    assert [item.outputs[Signal("SUM")] for item in expected] == [False, True, True, False]
    assert [item.outputs[Signal("CARRY")] for item in expected] == [False, False, False, True]


def test_incomplete_and_non_vector_inputs_are_rejected():
    circuit = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY=BUF(A)")
    incomplete = TestVector.from_mapping({})
    with pytest.raises(TestVectorError, match="index 0"):
        validate_test_vectors(circuit, [incomplete])
    with pytest.raises(TestVectorError, match="not a TestVector"):
        validate_test_vectors(circuit, [{}])


def test_test_vector_rejects_non_boolean_assignments():
    with pytest.raises(TestVectorError, match="boolean"):
        TestVector(((Signal("A"), 1),))


def test_random_vectors_are_unique_reproducible_and_width_correct():
    from circuitcheck.simulation import generate_random_test_vectors

    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        INPUT(C)
        OUTPUT(Y)
        Y = XOR(A, B, C)
    """)
    first = generate_random_test_vectors(circuit, 6, seed=17)
    second = generate_random_test_vectors(circuit, 6, seed=17)
    assert first == second
    assert len(first) == 6
    assert len({tuple(vector.as_dict().values()) for vector in first}) == 6
    assert all(len(vector.assignments) == 3 for vector in first)


def test_random_vectors_reject_invalid_count_and_excess_unique_request():
    from circuitcheck.simulation import generate_random_test_vectors

    circuit = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY=BUF(A)")
    with pytest.raises(ValueError, match="non-negative integer"):
        generate_random_test_vectors(circuit, -1)
    with pytest.raises(ValueError, match="non-negative integer"):
        generate_random_test_vectors(circuit, True)
    with pytest.raises(TestVectorError, match="only 2 combinations"):
        generate_random_test_vectors(circuit, 3, seed=1)
    with pytest.raises(ValueError, match="seed"):
        generate_random_test_vectors(circuit, 1, seed=1.5)


def test_random_generation_supports_zero_vectors_and_zero_input_circuit():
    from circuitcheck import Circuit
    from circuitcheck.simulation import generate_random_test_vectors

    assert generate_random_test_vectors(Circuit([], [], []), 1, seed=4)[0].assignments == ()
    assert generate_random_test_vectors(Circuit([], [], []), 0) == ()


def test_pattern_vectors_cover_standard_patterns_without_duplicates():
    from circuitcheck.simulation import generate_pattern_test_vectors

    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        INPUT(C)
        OUTPUT(Y)
        Y = AND(A, B, C)
    """)
    vectors = generate_pattern_test_vectors(circuit)
    patterns = [tuple(vector.as_dict().values()) for vector in vectors]
    assert patterns[:4] == [
        (False, False, False),
        (True, True, True),
        (False, True, False),
        (True, False, True),
    ]
    assert (True, False, False) in patterns
    assert (False, True, True) in patterns
    assert (False, False, True) in patterns
    assert (True, True, False) in patterns
    assert len(patterns) == len(set(patterns))
    assert all(len(pattern) == 3 for pattern in patterns)


def test_pattern_generation_deduplicates_small_width_patterns():
    from circuitcheck.simulation import generate_pattern_test_vectors

    one_input = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY=BUF(A)")
    vectors = generate_pattern_test_vectors(one_input)
    assert [tuple(vector.as_dict().values()) for vector in vectors] == [
        (False,), (True,)
    ]

    from circuitcheck import Circuit
    assert len(generate_pattern_test_vectors(Circuit([], [], []))) == 1


def test_random_generation_handles_input_spaces_larger_than_platform_sequence_limit():
    from circuitcheck import Circuit, Gate, GateType, Signal
    from circuitcheck.simulation import generate_random_test_vectors

    inputs = [Signal(f"I{index}") for index in range(65)]
    circuit = Circuit(
        primary_inputs=inputs,
        primary_outputs=[Signal("Y")],
        gates=[Gate.create(GateType.BUF, "Y", ["I0"])],
    )
    vectors = generate_random_test_vectors(circuit, 3, seed=12)
    assert len(vectors) == 3
    assert len({tuple(vector.as_dict().values()) for vector in vectors}) == 3
    assert all(len(vector.assignments) == 65 for vector in vectors)
