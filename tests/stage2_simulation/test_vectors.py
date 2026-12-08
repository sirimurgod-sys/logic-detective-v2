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
