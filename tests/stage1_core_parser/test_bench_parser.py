from pathlib import Path

import pytest

from circuitcheck import BenchParseError, BenchParser, GateType

ROOT = Path(__file__).resolve().parents[2]


def parse(source: str):
    return BenchParser.parse_text(source)


def test_simple_and_circuit():
    circuit = parse("INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY = AND(A,B)\n")
    assert len(circuit.gates) == 1
    assert circuit.topological_order[0].gate_type is GateType.AND


def test_all_supported_gate_types():
    source = """
INPUT(A)
INPUT(B)
OUTPUT(Y1)
OUTPUT(Y2)
OUTPUT(Y3)
OUTPUT(Y4)
OUTPUT(Y5)
OUTPUT(Y6)
OUTPUT(Y7)
OUTPUT(Y8)
OUTPUT(Y9)
Y1 = AND(A,B)
Y2 = NAND(A,B)
Y3 = OR(A,B)
Y4 = NOR(A,B)
Y5 = XOR(A,B)
Y6 = XNOR(A,B)
Y7 = NOT(A)
Y8 = BUF(B)
Y9 = BUFF(A)
"""
    circuit = parse(source)
    assert {gate.gate_type for gate in circuit.gates} == set(GateType)


def test_unary_and_multi_input_gates():
    circuit = parse("""
INPUT(A)
INPUT(B)
INPUT(C)
OUTPUT(N)
OUTPUT(M)
N = NOT(A)
M = AND(A, B, C)
""")
    assert len(circuit.get_driver("N").inputs) == 1
    assert len(circuit.get_driver("M").inputs) == 3


def test_whitespace_and_comments():
    circuit = parse("""
    * leading comment
    INPUT ( A ) # inline comment
    INPUT(B)
    OUTPUT ( Y )
    Y   =   XOR ( A , B )  * trailing comment
    """)
    assert circuit.get_driver("Y").gate_type is GateType.XOR


@pytest.mark.parametrize("source, message", [
    ("INPUT(A)\nINPUT(A)\nOUTPUT(Y)\nY=BUF(A)", "Duplicate INPUT"),
    ("INPUT(A)\nOUTPUT(Y)\nOUTPUT(Y)\nY=BUF(A)", "Duplicate OUTPUT"),
    ("INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nY=AND(A,B)\nY=OR(A,B)", "Duplicate gate output"),
    ("INPUT(A)\nINPUT(B)\nOUTPUT(Y)\nA=AND(A,B)\nY=BUF(A)", "also driven"),
    ("INPUT(A)\nOUTPUT(Y)\nY=AND(A,MISSING)", "Undefined input"),
    ("INPUT(A)\nOUTPUT(Y)", "Undriven primary output"),
    ("INPUT(A)\nOUTPUT(Y)\nY=NOT(A,B)", "exactly one"),
    ("INPUT(A)\nOUTPUT(Y)\nY=MAJ(A,A,A)", "Unsupported gate"),
    ("INPUT(A)\nOUTPUT(Y)\nX=NOT(Y)\nY=BUF(X)", "cycle"),
])
def test_invalid_circuits_are_rejected(source, message):
    with pytest.raises(BenchParseError, match=message):
        parse(source)


def test_topological_order_independent_of_definition_order():
    circuit = parse("""
INPUT(A)
INPUT(B)
OUTPUT(Y)
Z = AND(X, B)
X = XOR(A, B)
Y = OR(Z, X)
""")
    positions = {gate.output.name: i for i, gate in enumerate(circuit.topological_order)}
    assert positions["X"] < positions["Z"] < positions["Y"]


def test_half_adder_sample():
    circuit = BenchParser.parse_file(ROOT / "datasets/samples/half_adder.bench")
    assert [signal.name for signal in circuit.primary_inputs] == ["A", "B"]
    assert {signal.name for signal in circuit.primary_outputs} == {"SUM", "CARRY"}
    assert len(circuit.gates) == 2


def test_full_adder_sample():
    circuit = BenchParser.parse_file(ROOT / "datasets/samples/full_adder.bench")
    assert len(circuit.primary_inputs) == 3
    assert len(circuit.primary_outputs) == 2
    assert len(circuit.gates) == 5


def test_line_number_is_reported_for_syntax_error():
    with pytest.raises(BenchParseError, match=r"Line 3"):
        parse("INPUT(A)\nOUTPUT(Y)\nY = NOT(A,B)\n")
