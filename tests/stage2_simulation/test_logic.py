import pytest

from circuitcheck import Gate, GateType, Signal
from circuitcheck.simulation import GateEvaluationError, evaluate_gate


@pytest.mark.parametrize(
    "gate_type, inputs, expected",
    [
        (GateType.AND, (False, False), False),
        (GateType.AND, (True, True), True),
        (GateType.NAND, (True, True), False),
        (GateType.NAND, (True, False), True),
        (GateType.OR, (False, False), False),
        (GateType.OR, (False, True), True),
        (GateType.NOR, (False, False), True),
        (GateType.NOR, (True, False), False),
        (GateType.XOR, (False, True), True),
        (GateType.XOR, (True, True), False),
        (GateType.XNOR, (False, False), True),
        (GateType.XNOR, (True, False), False),
        (GateType.NOT, (False,), True),
        (GateType.NOT, (True,), False),
        (GateType.BUF, (False,), False),
        (GateType.BUFF, (True,), True),
    ],
)
def test_supported_gate_truth_values(gate_type, inputs, expected):
    gate = Gate(gate_type, Signal("Y"), tuple(Signal(f"I{i}") for i in range(len(inputs))))
    assert evaluate_gate(gate, inputs) is expected


def test_multi_input_parity_gates():
    xor = Gate.create(GateType.XOR, "X", ["A", "B", "C"])
    xnor = Gate.create(GateType.XNOR, "N", ["A", "B", "C"])
    assert evaluate_gate(xor, (True, True, True)) is True
    assert evaluate_gate(xnor, (True, True, True)) is False


def test_gate_evaluator_rejects_wrong_arity_and_non_boolean_values():
    gate = Gate.create(GateType.AND, "Y", ["A", "B"])
    with pytest.raises(GateEvaluationError, match="expects 2"):
        evaluate_gate(gate, (True,))
    with pytest.raises(GateEvaluationError, match="booleans"):
        evaluate_gate(gate, (1, 0))


def test_unary_buffer_variants_and_multi_input_gate_truth_tables():
    buf = Gate.create(GateType.BUF, "B", ["A"])
    buff = Gate.create(GateType.BUFF, "BB", ["A"])
    for value in (False, True):
        assert evaluate_gate(buf, (value,)) is value
        assert evaluate_gate(buff, (value,)) is value

    and_gate = Gate.create(GateType.AND, "AND3", ["A", "B", "C"])
    nand_gate = Gate.create(GateType.NAND, "NAND3", ["A", "B", "C"])
    or_gate = Gate.create(GateType.OR, "OR3", ["A", "B", "C"])
    nor_gate = Gate.create(GateType.NOR, "NOR3", ["A", "B", "C"])
    xor_gate = Gate.create(GateType.XOR, "XOR3", ["A", "B", "C"])
    xnor_gate = Gate.create(GateType.XNOR, "XNOR3", ["A", "B", "C"])
    for values in ((False, False, False), (True, False, True), (True, True, True)):
        parity = sum(values) % 2 == 1
        assert evaluate_gate(and_gate, values) is all(values)
        assert evaluate_gate(nand_gate, values) is (not all(values))
        assert evaluate_gate(or_gate, values) is any(values)
        assert evaluate_gate(nor_gate, values) is (not any(values))
        assert evaluate_gate(xor_gate, values) is parity
        assert evaluate_gate(xnor_gate, values) is (not parity)
