import pytest

from circuitcheck import BenchParser, Circuit, Gate, GateType, Signal
from circuitcheck.simulation import CircuitSimulator, SimulationError


def test_simulates_half_adder_all_inputs():
    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        OUTPUT(SUM)
        OUTPUT(CARRY)
        SUM = XOR(A, B)
        CARRY = AND(A, B)
    """)
    expected = {
        (False, False): (False, False),
        (False, True): (True, False),
        (True, False): (True, False),
        (True, True): (False, True),
    }
    for (a, b), (sum_value, carry_value) in expected.items():
        result = CircuitSimulator.simulate(circuit, {"A": a, "B": b})
        assert result.get_value("SUM") is sum_value
        assert result.output_values[Signal("CARRY")] is carry_value


def test_simulates_gates_independent_of_source_definition_order():
    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        OUTPUT(Y)
        Z = AND(X, B)
        Y = OR(Z, X)
        X = XOR(A, B)
    """)
    result = CircuitSimulator.simulate(circuit, {Signal("A"): True, Signal("B"): False})
    assert result.get_value("X") is True
    assert result.get_value("Z") is False
    assert result.get_value("Y") is True


def test_simulator_requires_exact_primary_inputs():
    circuit = Circuit([Signal("A"), Signal("B")], [Signal("Y")], [
        Gate.create(GateType.AND, "Y", ["A", "B"])
    ])
    with pytest.raises(SimulationError, match="missing: B"):
        CircuitSimulator.simulate(circuit, {"A": True})
    with pytest.raises(SimulationError, match="unexpected: C"):
        CircuitSimulator.simulate(circuit, {"A": True, "B": False, "C": True})


def test_simulator_rejects_non_boolean_inputs_and_does_not_mutate_circuit():
    circuit = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY=NOT(A)")
    with pytest.raises(SimulationError, match="boolean"):
        CircuitSimulator.simulate(circuit, {"A": 1})
    assert len(circuit.gates) == 1
    assert circuit.get_driver("Y").gate_type is GateType.NOT


def test_simulation_result_is_immutable():
    circuit = BenchParser.parse_text("INPUT(A)\nOUTPUT(Y)\nY=BUF(A)")
    result = CircuitSimulator.simulate(circuit, {"A": True})
    with pytest.raises(TypeError):
        result.signal_values[Signal("A")] = False


def test_simulates_full_adder_for_all_eight_combinations():
    circuit = BenchParser.parse_file("datasets/samples/full_adder.bench")
    for a in (False, True):
        for b in (False, True):
            for carry_in in (False, True):
                result = CircuitSimulator.simulate(
                    circuit, {"A": a, "B": b, "CIN": carry_in}
                )
                assert result.get_value("SUM") is (a ^ b ^ carry_in)
                assert result.get_value("COUT") is (
                    (a and b) or (a and carry_in) or (b and carry_in)
                )


def test_simulation_result_contains_every_internal_signal_and_primary_output():
    circuit = BenchParser.parse_text("""
        INPUT(A)
        INPUT(B)
        OUTPUT(Y)
        N1 = XOR(A, B)
        N2 = NAND(A, B)
        Y = AND(N1, N2)
    """)
    result = CircuitSimulator.simulate(circuit, {"A": True, "B": False})
    assert result.get_value("A") is True
    assert result.get_value("B") is False
    assert result.get_value("N1") is True
    assert result.get_value("N2") is True
    assert result.get_value("Y") is True
    assert dict(result.output_values) == {Signal("Y"): True}
