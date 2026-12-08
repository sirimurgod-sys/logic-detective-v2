import pytest

from circuitcheck import Circuit, Gate, GateType, Signal


def test_gate_arity_is_enforced():
    with pytest.raises(ValueError, match="exactly one"):
        Gate(GateType.NOT, Signal("Y"), (Signal("A"), Signal("B")))


def test_circuit_indexes_driver_dependents_and_fanin():
    gates = [
        Gate.create(GateType.XOR, "S", ["P", "Q"]),
        Gate.create(GateType.AND, "C", ["P", "Q"]),
    ]
    circuit = Circuit([Signal("P"), Signal("Q")], [Signal("S"), Signal("C")], gates)
    assert circuit.get_driver("S") == gates[0]
    assert circuit.get_dependents("P") == tuple(gates)
    assert circuit.fanin_cone("S") == frozenset({gates[0]})


def test_copy_and_replace_do_not_mutate_original():
    original_gate = Gate.create(GateType.AND, "Y", ["A", "B"])
    original = Circuit([Signal("A"), Signal("B")], [Signal("Y")], [original_gate])
    candidate = original.copy()
    candidate.replace_gate(original_gate, Gate.create(GateType.NAND, "Y", ["A", "B"]))
    assert original.get_driver("Y").gate_type is GateType.AND
    assert candidate.get_driver("Y").gate_type is GateType.NAND
