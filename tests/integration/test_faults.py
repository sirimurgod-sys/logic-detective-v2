"""Fault injection helpers used by the demo, the campaign and the tests themselves."""

import pytest

from circuitcheck.core import GateType
from circuitcheck.faults import (
    enumerate_single_faults,
    functionally_equivalent,
    inject_gate_substitution,
    parse_gate_type,
    random_fault,
    structural_differences,
)


def test_injection_changes_exactly_one_gate_and_leaves_the_golden_alone(load):
    golden = load("adder4")
    before = golden.gates
    faulty, fault = inject_gate_substitution(golden, "fa1_p", "XNOR")
    assert golden.gates == before
    assert structural_differences(golden, faulty) == ("fa1_p: XOR -> XNOR",)
    assert fault.original_type is GateType.XOR and fault.replacement_type is GateType.XNOR
    assert not functionally_equivalent(golden, faulty)


def test_injection_accepts_gate_type_objects_and_lowercase_names(load):
    a, _ = inject_gate_substitution(load("c17"), "N10", GateType.NOR)
    b, _ = inject_gate_substitution(load("c17"), "N10", "nor")
    assert a.gates == b.gates


@pytest.mark.parametrize("gate,to,message", [
    ("N10", "NAND", "must differ"),       # same type
    ("N10", "NOT", "compatible arity"),   # 2-input gate cannot become a NOT
    ("N1", "NOR", "No gate drives"),      # a primary input
    ("ZZZ", "NOR", "No gate drives"),     # unknown net
    ("N10", "FOO", "Unknown gate type"),
])
def test_bad_injections_are_rejected_with_a_clear_message(load, gate, to, message):
    with pytest.raises(ValueError, match=message):
        inject_gate_substitution(load("c17"), gate, to)


def test_parse_gate_type_is_case_and_space_insensitive():
    assert parse_gate_type("  nAnD ") is GateType.NAND


def test_equal_functions_are_not_listed_as_faults(load):
    for fault in enumerate_single_faults(load("adder4")):
        assert {fault.original_type, fault.replacement_type} != {GateType.BUF, GateType.BUFF}
        assert fault.original_type is not fault.replacement_type


def test_random_fault_is_reproducible_and_really_detectable(load):
    golden = load("mux4")
    first = random_fault(golden, seed=3)
    second = random_fault(golden, seed=3)
    assert first[1] == second[1]
    assert not functionally_equivalent(golden, first[0])


def test_random_fault_varies_with_the_seed(load):
    golden = load("adder4")
    assert len({random_fault(golden, seed=s)[1] for s in range(8)}) > 1


def test_random_fault_on_a_wide_circuit_is_screened_by_sampling(load):
    golden = load("adder16")
    faulty, fault = random_fault(golden, seed=1)
    assert structural_differences(golden, faulty)[0].startswith(f"{fault.gate_output}: ")


def test_equivalence_check_refuses_huge_input_spaces(load):
    with pytest.raises(ValueError, match="Exhaustive equivalence"):
        functionally_equivalent(load("adder16"), load("adder16"))


def test_structural_differences_describes_each_kind_of_change(load):
    golden = load("c17")
    assert structural_differences(golden, golden) == ()
    assert structural_differences(golden, inject_gate_substitution(golden, "N16", "OR")[0]) == ("N16: NAND -> OR",)
